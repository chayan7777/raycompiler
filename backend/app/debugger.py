"""Advanced AI-assisted Bug Finder, Static/Logic Analyzer, and Multi-Pass Auto-Debugger."""

from __future__ import annotations

import ast
import asyncio
import builtins
import difflib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Any, Optional

import httpx

from .languages import LANGUAGES, get_augmented_path, is_locally_available
from .packages import ensure_cpp_bits_header
from .runner import _build_exec_env, _detect_java_classname, _resolve_commands

_PYTHON_BUILTINS = set(dir(builtins)) | {"__name__", "__file__", "__doc__"}

_PYTHON_COMMON_IMPORTS: dict[str, str] = {
    "math": "import math",
    "json": "import json",
    "random": "import random",
    "sys": "import sys",
    "os": "import os",
    "re": "import re",
    "time": "import time",
    "datetime": "import datetime",
    "collections": "import collections",
    "itertools": "import itertools",
    "functools": "import functools",
    "pathlib": "import pathlib",
    "np": "import numpy as np",
    "pd": "import pandas as pd",
    "plt": "import matplotlib.pyplot as plt",
    "sns": "import seaborn as sns",
    "torch": "import torch",
    "cv2": "import cv2",
    "requests": "import requests",
}

_PYTHON_BUILTIN_SHADOW_NAMES = {
    "list",
    "dict",
    "set",
    "tuple",
    "str",
    "int",
    "float",
    "bool",
    "sum",
    "max",
    "min",
    "len",
    "id",
    "type",
    "input",
    "open",
    "range",
    "filter",
    "map",
    "zip",
}


def _bug(
    bug_id: str,
    line: Optional[int],
    severity: str,
    kind: str,
    message: str,
    suggestion: str,
    *,
    category: str = "runtime",
    auto_fixable: bool = False,
    code_snippet: Optional[str] = None,
) -> dict[str, Any]:
    return {
        "id": bug_id,
        "line": line,
        "severity": severity,
        "category": category,
        "kind": kind,
        "message": message,
        "suggestion": suggestion,
        "code_snippet": code_snippet,
        "auto_fixable": auto_fixable,
    }


def _attach_code_snippets(code: str, bugs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    lines = code.splitlines()
    for bug in bugs:
        ln = bug.get("line")
        if isinstance(ln, int) and 1 <= ln <= len(lines):
            bug["code_snippet"] = lines[ln - 1].rstrip()[:160]
        else:
            bug["code_snippet"] = None
    return bugs


def _collect_defined_names_in_node(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and isinstance(child.ctx, (ast.Store, ast.Del)):
            names.add(child.id)
        elif isinstance(child, ast.arg):
            names.add(child.arg)
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(child.name)
        elif isinstance(child, ast.Import):
            for alias in child.names:
                names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(child, ast.ImportFrom):
            for alias in child.names:
                if alias.name != "*":
                    names.add(alias.asname or alias.name)
        elif isinstance(child, ast.ExceptHandler) and child.name:
            names.add(child.name)
    return names


def _collect_loaded_names_in_node(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load):
            names.add(child.id)
    return names


def _resolve_attr_chain(node: ast.AST) -> Optional[str]:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _resolve_attr_chain(node.value)
        if base:
            return f"{base}.{node.attr}"
    return None


class _PythonSemanticVisitor(ast.NodeVisitor):
    """Scope-aware deep Python static, logic, security, and runtime analyzer."""

    def __init__(self, all_lines: list[str], deep: bool = True) -> None:
        self.all_lines = all_lines
        self.deep = deep
        self.scopes: list[set[str]] = [set(_PYTHON_BUILTINS)]
        self.zero_vars: dict[str, bool] = {}
        self.var_types: dict[str, str] = {}
        self.seq_lengths: dict[str, int] = {}
        self.dict_keys: dict[str, set[str]] = {}
        self.func_arities: dict[str, tuple[int, int]] = {}
        self.func_returns_value: dict[str, bool] = {}
        self.with_open_calls: set[int] = set()
        self.bugs: list[dict[str, Any]] = []
        self._seen_keys: set[tuple[Optional[int], str]] = set()
        self._in_function = False

    def _infer_expr_type(self, expr: ast.AST) -> Optional[str]:
        if isinstance(expr, ast.Constant):
            if isinstance(expr.value, bool):
                return "bool"
            if isinstance(expr.value, int):
                return "int"
            if isinstance(expr.value, float):
                return "float"
            if isinstance(expr.value, str):
                return "str"
            if expr.value is None:
                return "None"
        elif isinstance(expr, ast.List):
            return "list"
        elif isinstance(expr, ast.Tuple):
            return "tuple"
        elif isinstance(expr, ast.Dict):
            return "dict"
        elif isinstance(expr, ast.Set):
            return "set"
        elif isinstance(expr, ast.JoinedStr):
            return "str"
        elif isinstance(expr, ast.Name):
            return self.var_types.get(expr.id)
        elif isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name):
            if expr.func.id in {"str", "input"}:
                return "str"
            if expr.func.id in {"int", "len"}:
                return "int"
            if expr.func.id == "float":
                return "float"
            if expr.func.id in {"list", "range"}:
                return "list"
            if expr.func.id == "dict":
                return "dict"
        return None

    def _add(
        self,
        line: Optional[int],
        severity: str,
        kind: str,
        message: str,
        suggestion: str,
        *,
        category: str = "runtime",
        auto_fixable: bool = False,
    ) -> None:
        key = (line, kind + ":" + message)
        if key in self._seen_keys:
            return
        self._seen_keys.add(key)
        self.bugs.append(
            _bug(
                f"py-{len(self.bugs) + 1}",
                line,
                severity,
                kind,
                message,
                suggestion,
                category=category,
                auto_fixable=auto_fixable,
            )
        )

    def _is_bound(self, name: str) -> bool:
        return any(name in scope for scope in reversed(self.scopes))

    def _known_symbols(self) -> set[str]:
        merged: set[str] = set()
        for scope in self.scopes:
            merged |= scope
        return merged

    def _check_block_unreachable(self, stmts: list[ast.stmt]) -> None:
        terminated = False
        for stmt in stmts:
            if terminated:
                self._add(
                    getattr(stmt, "lineno", None),
                    "warning",
                    "Unreachable Code",
                    "Statement will never execute because control already exited this block.",
                    "Remove dead statements or move them before return/break/continue/raise.",
                    category="logic",
                )
                break
            if isinstance(stmt, (ast.Return, ast.Break, ast.Continue, ast.Raise)):
                terminated = True

    def visit_Module(self, node: ast.Module) -> None:
        self.scopes[-1] |= _collect_defined_names_in_node(node)
        loaded_module = _collect_loaded_names_in_node(node)

        # Pre-seed known argument types from module call sites (e.g. calc(1) -> param val is int)
        param_names_by_fn: dict[str, list[str]] = {}
        for stmt in node.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                param_names_by_fn[stmt.name] = [a.arg for a in [*stmt.args.posonlyargs, *stmt.args.args]]
        for call_node in ast.walk(node):
            if isinstance(call_node, ast.Call) and isinstance(call_node.func, ast.Name):
                p_list = param_names_by_fn.get(call_node.func.id)
                if p_list:
                    for p_name, arg_expr in zip(p_list, call_node.args):
                        t_arg = self._infer_expr_type(arg_expr)
                        if t_arg:
                            self.var_types.setdefault(p_name, t_arg)

        for stmt in node.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                has_val_ret = any(
                    isinstance(child, ast.Return) and child.value is not None
                    for child in ast.walk(stmt)
                )
                self.func_returns_value[stmt.name] = has_val_ret
                if stmt.args.vararg is None and stmt.args.kwarg is None and not stmt.args.kwonlyargs:
                    pos_count = len(stmt.args.posonlyargs) + len(stmt.args.args)
                    req_count = max(0, pos_count - len(stmt.args.defaults))
                    self.func_arities[stmt.name] = (req_count, pos_count)

            if self.deep and isinstance(stmt, (ast.Import, ast.ImportFrom)):
                for alias in stmt.names:
                    if alias.name == "*":
                        continue
                    bound = alias.asname or alias.name.split(".")[0]
                    if bound not in loaded_module and not bound.startswith("_"):
                        self._add(
                            stmt.lineno,
                            "info",
                            "Unused Import",
                            f"Imported module/symbol '{bound}' is never used.",
                            f"Remove unused import '{bound}' to keep code clean.",
                            category="style",
                            auto_fixable=True,
                        )

        self._check_block_unreachable(node.body)
        self.generic_visit(node)

    def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for default in [*node.args.defaults, *(d for d in node.args.kw_defaults if d is not None)]:
            if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                self._add(
                    getattr(default, "lineno", node.lineno),
                    "warning",
                    "Mutable Default",
                    f"Mutable default argument in function '{node.name}' shares state across calls.",
                    "Default to None and initialize inside the function body.",
                    category="logic",
                    auto_fixable=True,
                )

        # Check unconditional infinite recursion risk
        calls_self = any(
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Name)
            and child.func.id == node.name
            for child in ast.walk(node)
        )
        if calls_self:
            has_base_branch = any(
                isinstance(child, ast.If)
                and any(isinstance(sub, ast.Return) for sub in ast.walk(child))
                for child in ast.walk(node)
            )
            if not has_base_branch:
                self._add(
                    node.lineno,
                    "error",
                    "Infinite Recursion",
                    f"Recursive function '{node.name}' calls itself without a conditional base-case return.",
                    "Add an 'if' base case returning early before the recursive call.",
                    category="runtime",
                )

        func_scope: set[str] = set()
        arg_names: set[str] = set()
        for arg in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]:
            func_scope.add(arg.arg)
            arg_names.add(arg.arg)
        if node.args.vararg:
            func_scope.add(node.args.vararg.arg)
            arg_names.add(node.args.vararg.arg)
        if node.args.kwarg:
            func_scope.add(node.args.kwarg.arg)
            arg_names.add(node.args.kwarg.arg)
        func_scope |= _collect_defined_names_in_node(node)

        if self.deep:
            loaded_in_fn = _collect_loaded_names_in_node(node)
            global_or_nonlocal: set[str] = set()
            for child in ast.walk(node):
                if isinstance(child, (ast.Global, ast.Nonlocal)):
                    global_or_nonlocal.update(child.names)
            for child in ast.walk(node):
                if (
                    isinstance(child, ast.Assign)
                    and len(child.targets) == 1
                    and isinstance(child.targets[0], ast.Name)
                ):
                    target_name = child.targets[0].id
                    if (
                        target_name not in loaded_in_fn
                        and target_name not in global_or_nonlocal
                        and target_name not in arg_names
                        and not target_name.startswith("_")
                    ):
                        self._add(
                            child.lineno,
                            "info",
                            "Unused Variable",
                            f"Local variable '{target_name}' in '{node.name}' is assigned but never read.",
                            f"Use '{target_name}' or rename it to '_{target_name}' if intentional.",
                            category="style",
                        )

        self.scopes.append(func_scope)
        prev_in_fn = self._in_function
        self._in_function = True
        self._check_block_unreachable(node.body)
        self.generic_visit(node)
        self._in_function = prev_in_fn
        self.scopes.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_func(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_func(node)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        lam_scope = {
            arg.arg
            for arg in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        }
        if node.args.vararg:
            lam_scope.add(node.args.vararg.arg)
        if node.args.kwarg:
            lam_scope.add(node.args.kwarg.arg)
        self.scopes.append(lam_scope)
        self.visit(node.body)
        self.scopes.pop()

    def _visit_comprehension(
        self,
        node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
        elts: list[ast.AST],
    ) -> None:
        comp_scope: set[str] = set()
        for gen in node.generators:
            self.visit(gen.iter)
            comp_scope |= _collect_defined_names_in_node(gen.target)
            self.scopes.append(comp_scope)
            for cond in gen.ifs:
                self.visit(cond)
            self.scopes.pop()
        self.scopes.append(comp_scope)
        for elt in elts:
            self.visit(elt)
        self.scopes.pop()

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._visit_comprehension(node, [node.elt])

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._visit_comprehension(node, [node.elt])

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._visit_comprehension(node, [node.elt])

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._visit_comprehension(node, [node.key, node.value])

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            if isinstance(target, ast.Name):
                if (
                    self.deep
                    and not self._in_function
                    and target.id in _PYTHON_BUILTIN_SHADOW_NAMES
                ):
                    self._add(
                        node.lineno,
                        "warning",
                        "Shadows Built-in",
                        f"Assigning to '{target.id}' shadows Python's built-in '{target.id}()'.",
                        f"Rename the variable (e.g. '{target.id}_val') to preserve built-in '{target.id}'.",
                        category="logic",
                    )
                if isinstance(node.value, ast.Constant) and node.value.value == 0:
                    self.zero_vars[target.id] = True
                else:
                    self.zero_vars[target.id] = False
                inferred = self._infer_expr_type(node.value)
                if inferred:
                    self.var_types[target.id] = inferred
                else:
                    self.var_types.pop(target.id, None)
                if isinstance(node.value, (ast.List, ast.Tuple)):
                    self.seq_lengths[target.id] = len(node.value.elts)
                elif isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    self.seq_lengths[target.id] = len(node.value.value)
                else:
                    self.seq_lengths.pop(target.id, None)
                if isinstance(node.value, ast.Dict):
                    lit_keys = {
                        str(k.value)
                        for k in node.value.keys
                        if isinstance(k, ast.Constant) and isinstance(k.value, str)
                    }
                    if len(lit_keys) == len(node.value.keys):
                        self.dict_keys[target.id] = lit_keys
                    else:
                        self.dict_keys.pop(target.id, None)
                else:
                    self.dict_keys.pop(target.id, None)
                if (
                    isinstance(node.value, ast.Call)
                    and isinstance(node.value.func, ast.Name)
                    and node.value.func.id in self.func_returns_value
                    and not self.func_returns_value[node.value.func.id]
                ):
                    self._add(
                        node.lineno,
                        "warning",
                        "Missing Return Value",
                        f"Function '{node.value.func.id}()' does not return a value (returns None).",
                        f"Add a 'return' statement inside '{node.value.func.id}'.",
                        category="logic",
                    )
                if (
                    isinstance(node.value, ast.Name)
                    and node.value.id == target.id
                ):
                    self._add(
                        node.lineno,
                        "warning",
                        "Redundant Self-Assignment",
                        f"Variable '{target.id} = {target.id}' assigns a variable to itself.",
                        "Remove or update the right-hand expression.",
                        category="logic",
                    )
        self.generic_visit(node)

    def visit_With(self, node: ast.With) -> None:
        for item in node.items:
            if (
                isinstance(item.context_expr, ast.Call)
                and isinstance(item.context_expr.func, ast.Name)
                and item.context_expr.func.id == "open"
            ):
                self.with_open_calls.add(id(item.context_expr))
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        if isinstance(node.iter, ast.Name):
            col_name = node.iter.id
            for stmt in node.body:
                for child in ast.walk(stmt):
                    mutated = False
                    if (
                        isinstance(child, ast.Call)
                        and isinstance(child.func, ast.Attribute)
                        and isinstance(child.func.value, ast.Name)
                        and child.func.value.id == col_name
                        and child.func.attr in {"remove", "pop", "clear", "append", "extend"}
                    ):
                        mutated = True
                    elif (
                        isinstance(child, ast.Delete)
                        and any(
                            isinstance(t, ast.Subscript)
                            and isinstance(t.value, ast.Name)
                            and t.value.id == col_name
                            for t in child.targets
                        )
                    ):
                        mutated = True
                    if mutated:
                        self._add(
                            getattr(child, "lineno", node.lineno),
                            "error",
                            "Mutation During Iteration",
                            f"Mutating '{col_name}' while iterating over it skips elements or raises RuntimeError.",
                            f"Iterate over a shallow copy: 'for ... in list({col_name}):'.",
                            category="runtime",
                            auto_fixable=True,
                        )
                        break
        self._check_block_unreachable(node.body)
        self.generic_visit(node)

    def visit_If(self, node: ast.If) -> None:
        if isinstance(node.test, ast.Constant) and node.test.value is False:
            self._add(
                node.lineno,
                "warning",
                "Dead Branch",
                "Condition is always False; this block will never execute.",
                "Fix the condition or remove the dead branch.",
                category="logic",
            )
        self._check_block_unreachable(node.body)
        self._check_block_unreachable(node.orelse)
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        for op, comp in zip(node.ops, node.comparators):
            if isinstance(op, (ast.Is, ast.IsNot)):
                is_literal = isinstance(comp, ast.Constant) and isinstance(comp.value, (int, float, str)) and not isinstance(comp.value, bool)
                left_literal = isinstance(node.left, ast.Constant) and isinstance(node.left.value, (int, float, str)) and not isinstance(node.left.value, bool)
                if is_literal or left_literal:
                    expected = "'=='" if isinstance(op, ast.Is) else "'!='"
                    self._add(
                        node.lineno,
                        "warning",
                        "Identity vs Equality",
                        f"Comparing literals with '{'is' if isinstance(op, ast.Is) else 'is not'}' compares object identity rather than value.",
                        f"Use {expected} to compare values reliably.",
                        category="logic",
                        auto_fixable=True,
                    )
            elif (
                len(node.ops) == 1
                and isinstance(node.left, ast.Name)
                and isinstance(comp, ast.Name)
                and node.left.id == comp.id
            ):
                self._add(
                    node.lineno,
                    "warning",
                    "Self Comparison",
                    f"Comparing '{node.left.id}' with itself always evaluates to a constant.",
                    "Compare against the intended second variable or value.",
                    category="logic",
                )
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        # Detect arr[len(arr)] exact off-by-one bug
        if (
            isinstance(node.value, ast.Name)
            and isinstance(node.slice, ast.Call)
            and isinstance(node.slice.func, ast.Name)
            and node.slice.func.id == "len"
            and len(node.slice.args) == 1
            and isinstance(node.slice.args[0], ast.Name)
            and node.slice.args[0].id == node.value.id
        ):
            name = node.value.id
            self._add(
                node.lineno,
                "error",
                "IndexError (Off-by-One)",
                f"'{name}[len({name})]' is out of bounds because valid indices run 0..len({name})-1.",
                f"Use '{name}[len({name}) - 1]' or '{name}[-1]' for the last element.",
                category="runtime",
                auto_fixable=True,
            )
        elif (
            isinstance(node.value, ast.Name)
            and node.value.id in self.seq_lengths
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, int)
            and not isinstance(node.slice.value, bool)
        ):
            n_len = self.seq_lengths[node.value.id]
            idx_val = node.slice.value
            if idx_val >= n_len or idx_val < -n_len:
                self._add(
                    node.lineno,
                    "error",
                    "IndexError (Out of Bounds)",
                    f"Index {idx_val} is out of bounds for '{node.value.id}' of length {n_len}.",
                    f"Use index 0..{max(0, n_len - 1)} or '{node.value.id}[-1]'.",
                    category="runtime",
                    auto_fixable=True,
                )
        elif (
            isinstance(node.value, ast.Name)
            and node.value.id in self.dict_keys
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, str)
            and isinstance(node.ctx, ast.Load)
        ):
            key_str = node.slice.value
            if key_str not in self.dict_keys[node.value.id]:
                self._add(
                    node.lineno,
                    "error",
                    "KeyError (Missing Key)",
                    f"Key '{key_str}' is not present in dictionary '{node.value.id}'.",
                    f"Use '{node.value.id}.get({key_str!r})' for safe lookup.",
                    category="runtime",
                    auto_fixable=True,
                )
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is None:
            self._add(
                node.lineno,
                "warning",
                "Bare Except",
                "Bare 'except:' catches system exits and hides unexpected errors.",
                "Specify a concrete exception such as 'except Exception as err:'.",
                category="logic",
                auto_fixable=True,
            )
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        if isinstance(node.test, ast.Constant) and node.test.value is True:
            has_exit = any(
                isinstance(n, (ast.Break, ast.Return, ast.Raise, ast.Yield))
                for n in ast.walk(node)
            )
            if not has_exit:
                self._add(
                    node.lineno,
                    "warning",
                    "Infinite Loop Risk",
                    "'while True:' loop has no break, return, yield, or raise exit.",
                    "Add a termination condition or break statement.",
                    category="logic",
                )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        chain = _resolve_attr_chain(node.func)
        if chain in {"eval", "exec"}:
            self._add(
                node.lineno,
                "warning",
                "Unsafe Code Execution",
                f"Using '{chain}()' evaluates arbitrary strings and introduces code-injection risk.",
                "Prefer 'ast.literal_eval()' or explicit parsing logic.",
                category="security",
            )
        elif chain in {"pickle.loads", "pickle.load"}:
            self._add(
                node.lineno,
                "warning",
                "Unsafe Deserialization",
                "pickle deserialization on untrusted data can execute arbitrary code.",
                "Use JSON or another safe serialization format.",
                category="security",
            )
        elif chain and chain.startswith("subprocess.") and any(
            kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True
            for kw in node.keywords
        ):
            self._add(
                node.lineno,
                "warning",
                "Shell Injection Risk",
                "'shell=True' passes the command through a shell interpreter.",
                "Pass a list of arguments without 'shell=True'.",
                category="security",
            )
        elif chain == "open" and id(node) not in self.with_open_calls and self.deep:
            self._add(
                node.lineno,
                "warning",
                "Unclosed File Handle",
                "'open()' called outside a 'with' block risks leaking file descriptors.",
                "Use 'with open(...) as f:' so the file closes automatically.",
                category="performance",
            )
        elif chain == "len" and len(node.args) == 1:
            arg_t = self._infer_expr_type(node.args[0])
            if arg_t in {"int", "float", "bool", "None"}:
                self._add(
                    node.lineno,
                    "error",
                    "TypeError",
                    f"Object of type '{arg_t}' has no len().",
                    "Pass a sequence or collection (list, str, dict, set) to len().",
                    category="runtime",
                )
        elif (
            isinstance(node.func, ast.Name)
            and node.func.id in self.func_arities
            and not any(isinstance(a, ast.Starred) for a in node.args)
            and not node.keywords
        ):
            req_a, max_a = self.func_arities[node.func.id]
            got_a = len(node.args)
            if got_a < req_a or got_a > max_a:
                self._add(
                    node.lineno,
                    "error",
                    "TypeError (Argument Count)",
                    f"'{node.func.id}()' expects {req_a}..{max_a} argument(s) but got {got_a}.",
                    f"Pass between {req_a} and {max_a} argument(s) to '{node.func.id}()'.",
                    category="runtime",
                )
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)):
            is_literal_zero = isinstance(node.right, ast.Constant) and node.right.value == 0
            is_known_zero_var = isinstance(node.right, ast.Name) and self.zero_vars.get(node.right.id, False)
            if is_literal_zero or is_known_zero_var:
                self._add(
                    node.lineno,
                    "error",
                    "ZeroDivisionError",
                    "Division or modulo by zero will crash at runtime.",
                    "Guard against a zero divisor before dividing.",
                    category="runtime",
                    auto_fixable=True,
                )
        elif isinstance(node.op, ast.Add):
            left_t = self._infer_expr_type(node.left)
            right_t = self._infer_expr_type(node.right)
            if (left_t == "str" and right_t in {"int", "float"}) or (
                right_t == "str" and left_t in {"int", "float"}
            ):
                self._add(
                    node.lineno,
                    "error",
                    "TypeError (str + number)",
                    "Cannot concatenate 'str' and number directly with '+'.",
                    "Wrap the number in str(...) or use an f-string.",
                    category="runtime",
                    auto_fixable=True,
                )
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load) and not self._is_bound(node.id):
            suggestion = "Define or import this symbol before using it."
            auto_fix = True
            if node.id in _PYTHON_COMMON_IMPORTS:
                suggestion = f"Add '{_PYTHON_COMMON_IMPORTS[node.id]}' at the top."
            else:
                matches = difflib.get_close_matches(node.id, list(self._known_symbols()), n=1, cutoff=0.72)
                if matches:
                    suggestion = f"Did you mean '{matches[0]}'?"
                else:
                    auto_fix = False
            self._add(
                node.lineno,
                "error",
                "NameError",
                f"Undefined name '{node.id}'.",
                suggestion,
                category="runtime",
                auto_fixable=auto_fix,
            )


def _extract_runtime_bugs(language: str, last_output: str) -> list[dict[str, Any]]:
    text = (last_output or "").strip()
    if not text:
        return []
    bugs: list[dict[str, Any]] = []
    if language == "python":
        line_matches = re.findall(r'File\s+"[^"]+",\s+line\s+(\d+)', text)
        err_line = int(line_matches[-1]) if line_matches else None
        exc_match = re.findall(
            r"^([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception)):\s*(.+)$",
            text,
            flags=re.MULTILINE,
        )
        if exc_match:
            kind, msg = exc_match[-1]
            suggestion = "Inspect the failing expression and click Debug with AI to auto-repair."
            if "ZeroDivisionError" in kind:
                suggestion = "Guard the denominator with a non-zero check before dividing."
            elif "IndexError" in kind:
                suggestion = "Check loop bounds and slice/index length before indexing."
            elif "TypeError" in kind:
                suggestion = "Ensure operand types match (e.g. convert int with str(...) or int(...))."
            elif "KeyError" in kind:
                suggestion = "Use dict.get(key, default) or verify the key exists before lookup."
            bugs.append(
                _bug(
                    "rt-1",
                    err_line,
                    "error",
                    kind,
                    msg.strip(),
                    suggestion,
                    category="runtime",
                    auto_fixable=kind in {
                        "ZeroDivisionError",
                        "IndexError",
                        "TypeError",
                        "KeyError",
                        "ValueError",
                        "AttributeError",
                        "NameError",
                        "UnboundLocalError",
                    },
                )
            )
    else:
        for idx, raw_line in enumerate(text.splitlines()):
            if re.search(
                r"\b(error|exception|fatal|panic|undefined|syntaxerror|referenceerror|typeerror|segmentation fault)\b",
                raw_line,
                re.IGNORECASE,
            ):
                m_line = re.search(r"(?:line\s+|:)(\d+)(?::\d+)?", raw_line, re.IGNORECASE)
                ln = int(m_line.group(1)) if m_line else None
                bugs.append(
                    _bug(
                        f"rt-{idx + 1}",
                        ln,
                        "error",
                        "Runtime / Compiler Error",
                        raw_line.strip()[:220],
                        "Review the highlighted line or click Debug with AI.",
                        category="runtime",
                        auto_fixable=True,
                    )
                )
                if len(bugs) >= 6:
                    break
    return bugs


def _analyze_python(code: str, last_output: str, deep: bool = True) -> list[dict[str, Any]]:
    lines = code.splitlines()
    try:
        tree = ast.parse(code)
    except SyntaxError:
        # Incrementally collect ALL syntax errors across the file, then scan recovered AST for semantic bugs
        syntax_bugs: list[dict[str, Any]] = []
        work = code.replace("\t", "    ")
        seen_syn: set[tuple[Optional[int], str]] = set()
        for idx_step in range(14):
            try:
                tree = ast.parse(work)
                break
            except SyntaxError as exc:
                msg = exc.msg or "Invalid Python syntax"
                key = (exc.lineno, msg)
                if key not in seen_syn:
                    seen_syn.add(key)
                    work_lines = work.splitlines()
                    bad_line = (
                        work_lines[exc.lineno - 1].strip()
                        if exc.lineno and 1 <= exc.lineno <= len(work_lines)
                        else ""
                    )
                    suggestion = "Fix the syntax error on this line."
                    if "expected ':'" in msg or (
                        re.match(r"^(if|elif|else|for|while|def|class|try|except|finally|with)\b", bad_line)
                        and not bad_line.endswith(":")
                    ):
                        suggestion = "Add a trailing ':' at the end of the statement."
                    elif "cannot assign" in msg or (
                        "invalid syntax" in msg and re.match(r"^(if|elif|while)\b.*[^=!<>]=[^=]", bad_line)
                    ):
                        suggestion = "Use '==' for comparison instead of '=' assignment."
                    elif "Missing parentheses in call to 'print'" in msg:
                        suggestion = "Wrap print arguments in parentheses: print(...)."
                    elif "unterminated" in msg or "EOL while scanning" in msg:
                        suggestion = "Close the unclosed string quote."
                    elif "was never closed" in msg or "unexpected EOF" in msg or "unmatched" in msg:
                        suggestion = "Fix unmatched parentheses, brackets, or braces."
                    syntax_bugs.append(
                        _bug(
                            f"py-syntax-{len(syntax_bugs) + 1}",
                            exc.lineno,
                            "error",
                            type(exc).__name__,
                            msg,
                            suggestion,
                            category="syntax",
                            auto_fixable=True,
                        )
                    )
                next_work, step_changes = _fix_python_syntax_step(work)
                if not step_changes or next_work == work:
                    break
                work = next_work

        try:
            recovered_tree = ast.parse(work)
            visitor = _PythonSemanticVisitor(work.splitlines(), deep=deep)
            visitor.visit(recovered_tree)
            existing_keys = {(b.get("line"), b.get("kind")) for b in syntax_bugs}
            for sem in visitor.bugs:
                if (sem.get("line"), sem.get("kind")) not in existing_keys:
                    syntax_bugs.append(sem)
        except SyntaxError:
            pass
        return syntax_bugs

    visitor = _PythonSemanticVisitor(lines, deep=deep)
    visitor.visit(tree)
    bugs = visitor.bugs
    rt_bugs = _extract_runtime_bugs("python", last_output)
    for rt in rt_bugs:
        if not any(b.get("kind") == rt.get("kind") and b.get("line") == rt.get("line") for b in bugs):
            bugs.append(rt)
    return bugs


def _normalize_diag_quotes(text: str) -> str:
    """Normalize Unicode curly quotes emitted by GCC/Clang to ASCII quotes."""
    return (
        text.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )


def _humanize_compiler_suggestion(language: str, message: str) -> tuple[str, bool, str]:
    """Return (suggestion, auto_fixable, category) for raw compiler diagnostic text."""
    low = _normalize_diag_quotes(message).lower()
    if "expected ';'" in low or "missing ';'" in low:
        return ("Add the missing ';' statement terminator.", True, "syntax")
    if "expected '}'" in low or "at end of input" in low:
        return ("Close the unclosed block with '}'.", True, "syntax")
    if "was not declared in this scope" in low or "cannot find symbol" in low or "undefined" in low:
        return ("Check spelling, variable declaration, or missing header/import.", True, "runtime")
    if "missing return statement" in low:
        return ("Add a return statement on every control-flow path.", False, "logic")
    if "unused" in low:
        return ("Remove the unused variable/import or mark it intentionally.", True, "style")
    if "warning" in low:
        return ("Review compiler warning to prevent subtle bugs.", False, "logic")
    return ("Fix this diagnostic or click Debug with AI to repair automatically.", True, "syntax")


def _parse_compiler_diagnostics(language: str, raw: str, limit: int = 50) -> list[dict[str, Any]]:
    bugs: list[dict[str, Any]] = []
    seen: set[tuple[Optional[int], str]] = set()
    lines = raw.splitlines()
    for i, text_line in enumerate(lines):
        clean = text_line.strip()
        if not clean:
            continue
        parsed_line: Optional[int] = None
        severity = "error"
        message = ""

        if language in {"cpp", "c", "java", "go", "php", "ruby"}:
            m = re.match(
                r"^(?:.+?):(\d+)(?::\d+)?:\s*(?:(error|warning|fatal error|note|Parse error|SyntaxError):\s*)?(.+)$",
                clean,
                re.IGNORECASE,
            )
            if m:
                sev_raw = (m.group(2) or "error").lower()
                if sev_raw == "note":
                    continue
                parsed_line = int(m.group(1))
                severity = "warning" if "warn" in sev_raw else "error"
                message = m.group(3).strip()
        elif language == "typescript":
            m = re.match(r"^.+?\((\d+),\d+\):\s*(error|warning)\s+TS\d+:\s*(.+)$", clean)
            if m:
                parsed_line = int(m.group(1))
                severity = m.group(2).lower()
                message = m.group(3).strip()
        elif language == "rust":
            m = re.match(r"^(error|warning)(?:\[[^\]]+\])?:\s*(.+)$", clean)
            if m and "aborting due to" not in clean and "could not compile" not in clean:
                severity = m.group(1).lower()
                message = m.group(2).strip()
                for nxt in lines[i + 1 : i + 4]:
                    loc = re.search(r"-->\s*[^:]+:(\d+):\d+", nxt)
                    if loc:
                        parsed_line = int(loc.group(1))
                        break
        elif language == "bash":
            m = re.search(r"line\s+(\d+):\s*(.+)$", clean)
            if m:
                parsed_line = int(m.group(1))
                message = m.group(2).strip()
        elif language == "javascript":
            if "SyntaxError:" in clean:
                message = clean.split("SyntaxError:", 1)[1].strip() or clean
                for prev in reversed(lines[: i + 1]):
                    ln = re.search(r":(\d+)\s*$", prev)
                    if ln:
                        parsed_line = int(ln.group(1))
                        break

        if not message and re.search(r"^(?:Parse|Fatal)?\s*error\b", clean, re.IGNORECASE):
            m_on = re.search(r"on line\s+(\d+)", clean, re.IGNORECASE)
            parsed_line = int(m_on.group(1)) if m_on else None
            message = clean

        if message and (parsed_line, message) not in seen:
            seen.add((parsed_line, message))
            suggestion, auto_fix, category = _humanize_compiler_suggestion(language, message)
            bugs.append(
                _bug(
                    f"{language}-{len(bugs) + 1}",
                    parsed_line,
                    severity,
                    "Compiler Diagnostic" if severity == "error" else "Compiler Warning",
                    message[:240],
                    suggestion,
                    category=category,
                    auto_fixable=auto_fix,
                )
            )
            if len(bugs) >= limit:
                break
    return bugs


def _scan_brace_language_heuristics(
    language: str,
    code: str,
    deep: bool = True,
) -> list[dict[str, Any]]:
    """Detect logic, off-by-one, security, and resource bugs across non-Python languages."""
    findings: list[dict[str, Any]] = []
    lines = code.splitlines()

    for idx, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith(("//", "/*", "*", "#")):
            continue

        # 1) Single '=' assignment inside if/while condition
        if language in {"cpp", "c", "java", "javascript", "typescript", "php"}:
            if re.search(r"\b(?:if|while)\s*\([^)=!<>]+(?<![=!<>])=(?!=)[^)]+\)", stripped):
                findings.append(
                    _bug(
                        f"heur-assign-{idx}",
                        idx,
                        "warning",
                        "Assignment in Condition",
                        "Possible accidental assignment '=' inside boolean condition.",
                        "Use '==' (or '===' in JS/TS) unless assignment is intentional.",
                        category="logic",
                        auto_fixable=True,
                    )
                )

        # 2) Off-by-one loop bound (<= .length / <= .size())
        if language in {"cpp", "java", "javascript", "typescript"}:
            if re.search(r"for\s*\([^;]*;\s*[A-Za-z_]\w*\s*<=\s*[A-Za-z_]\w*(?:\.length|\.size\(\))", stripped):
                findings.append(
                    _bug(
                        f"heur-obo-{idx}",
                        idx,
                        "error",
                        "Off-by-One Loop Bound",
                        "Loop uses '<=' with length/size, causing an out-of-bounds access on the last iteration.",
                        "Change '<=' to '<' so the index stays strictly within bounds.",
                        category="runtime",
                        auto_fixable=True,
                    )
                )

        # 3) Security hazards in C/C++ or JS/TS
        if deep and language in {"cpp", "c"}:
            if re.search(r"\b(?:gets|strcpy|sprintf)\s*\(", stripped):
                findings.append(
                    _bug(
                        f"heur-sec-{idx}",
                        idx,
                        "warning",
                        "Buffer Overflow Risk",
                        "Unsafe C string I/O function without bounds checking.",
                        "Prefer bounded alternatives such as fgets(), strncpy(), or snprintf().",
                        category="security",
                    )
                )
        if deep and language in {"javascript", "typescript"}:
            if re.search(r"\beval\s*\(", stripped) or ".innerHTML" in stripped:
                findings.append(
                    _bug(
                        f"heur-jssec-{idx}",
                        idx,
                        "warning",
                        "Injection / XSS Risk",
                        "eval() or direct innerHTML assignment risks executing untrusted input.",
                        "Use JSON.parse() or textContent instead.",
                        category="security",
                    )
                )

    # 4) C malloc without free heuristic
    if deep and language == "c":
        if re.search(r"\b(?:malloc|calloc)\s*\(", code) and not re.search(r"\bfree\s*\(", code):
            findings.append(
                _bug(
                    "heur-mem-1",
                    next((i for i, l in enumerate(lines, 1) if "malloc(" in l or "calloc(" in l), None),
                    "warning",
                    "Potential Memory Leak",
                    "Dynamic allocation detected without matching free().",
                    "Call free(...) once allocated memory is no longer needed.",
                    category="performance",
                )
            )
    return findings


def _analyze_with_compiler(
    language: str,
    code: str,
    last_output: str,
    deep: bool = True,
) -> list[dict[str, Any]]:
    spec = LANGUAGES.get(language)
    bugs: list[dict[str, Any]] = []
    if spec is not None and is_locally_available(spec):
        with tempfile.TemporaryDirectory(prefix="ray_dbg_") as tmp_dir:
            workdir = Path(tmp_dir)
            env = _build_exec_env(language)
            search_path = env.get("PATH") or get_augmented_path()

            if language == "java":
                classname = _detect_java_classname(code)
                src_path = workdir / f"{classname}.java"
            else:
                src_path = workdir / spec.filename
            src_path.write_text(code, encoding="utf-8")

            cmd: Optional[list[str]] = None
            if language == "cpp":
                inc = ensure_cpp_bits_header()
                gpp = shutil.which("g++", path=search_path) or "g++"
                cmd = [gpp, "-std=c++20", "-fsyntax-only", "-Wall", "-Wextra", f"-I{inc}", str(src_path)]
            elif language == "c":
                gcc = shutil.which("gcc", path=search_path) or "gcc"
                cmd = [gcc, "-fsyntax-only", "-Wall", "-Wextra", str(src_path)]
            elif language == "java":
                javac = shutil.which("javac", path=search_path) or "javac"
                cmd = [javac, "-Xlint:all", str(src_path)]
            elif language == "javascript":
                node = shutil.which("node", path=search_path) or "node"
                cmd = [node, "--check", str(src_path)]
            elif language == "typescript":
                tsc = shutil.which("tsc", path=search_path)
                if tsc:
                    cmd = [tsc, "--noEmit", "--target", "ES2022", "--module", "commonjs", str(src_path)]
            elif language == "bash":
                bash = shutil.which("bash", path=search_path) or "bash"
                cmd = [bash, "-n", str(src_path)]
            elif language == "go":
                go_bin = shutil.which("go", path=search_path) or "go"
                cmd = [go_bin, "build", "-o", str(workdir / "chk.out"), str(src_path)]
            elif language == "rust":
                rustc = shutil.which("rustc", path=search_path) or "rustc"
                cmd = [rustc, "--emit=metadata", "--out-dir", str(workdir), str(src_path)]
            elif language == "ruby":
                ruby = shutil.which("ruby", path=search_path) or "ruby"
                cmd = [ruby, "-c", str(src_path)]
            elif language == "php":
                php = shutil.which("php", path=search_path) or "php"
                cmd = [php, "-l", str(src_path)]

            if cmd:
                try:
                    proc = subprocess.run(
                        cmd,
                        cwd=workdir,
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=12,
                    )
                    combined = "\n".join(p for p in (proc.stderr, proc.stdout) if p).strip()
                    if proc.returncode != 0 or ("warning:" in combined.lower() and language in {"cpp", "c", "rust"}):
                        bugs = _parse_compiler_diagnostics(language, combined)
                        if proc.returncode != 0 and not bugs and combined:
                            bugs.append(
                                _bug(
                                    f"{language}-1",
                                    None,
                                    "error",
                                    "Syntax / Compile Error",
                                    combined.splitlines()[0][:240],
                                    "Review the error message or click Debug with AI.",
                                    category="syntax",
                                    auto_fixable=True,
                                )
                            )
                except (subprocess.TimeoutExpired, OSError):
                    pass

    heuristics = _scan_brace_language_heuristics(language, code, deep=deep)
    for h in heuristics:
        if not any(b.get("line") == h.get("line") and b.get("kind") == h.get("kind") for b in bugs):
            bugs.append(h)

    if not bugs:
        bugs.extend(_extract_runtime_bugs(language, last_output))
    return bugs


def _compute_metrics(bugs: list[dict[str, Any]]) -> tuple[int, dict[str, Any]]:
    err_count = sum(1 for b in bugs if b.get("severity") == "error")
    warn_count = sum(1 for b in bugs if b.get("severity") == "warning")
    info_count = sum(1 for b in bugs if b.get("severity") == "info")
    auto_fixable_count = sum(1 for b in bugs if b.get("auto_fixable"))

    by_category: dict[str, int] = {}
    for b in bugs:
        cat = str(b.get("category") or "runtime")
        by_category[cat] = by_category.get(cat, 0) + 1

    raw_score = 100 - (err_count * 20) - (warn_count * 8) - (info_count * 3)
    score = max(0, min(100, raw_score)) if bugs else 100
    return score, {
        "errors": err_count,
        "warnings": warn_count,
        "info": info_count,
        "auto_fixable": auto_fixable_count,
        "by_category": by_category,
    }


def _needs_interactive_stdin(language: str, code: str) -> bool:
    if language == "python":
        return bool(re.search(r"\binput\s*\(|sys\.stdin\.read", code))
    if language in {"cpp", "c"}:
        return bool(re.search(r"\b(cin\s*>>|getline\s*\(|scanf\s*\(|fgets\s*\(|gets\s*\()", code))
    if language == "java":
        return bool(re.search(r"\bScanner\s*\(\s*System\.in|BufferedReader\s*\(", code))
    return bool(re.search(r"\b(readline|prompt\s*\(|gets\b)", code))


def _dry_run_runtime_check(language: str, code: str) -> tuple[bool, list[dict[str, Any]], str]:
    """Run a fast finite non-interactive sandbox dry-run to catch runtime exceptions."""
    if language == "html":
        return False, [], ""
    spec = LANGUAGES.get(language)
    if spec is None or not is_locally_available(spec):
        return False, [], ""
    if _needs_interactive_stdin(language, code):
        return False, [], ""

    try:
        with tempfile.TemporaryDirectory(prefix="ray_dry_") as tmp_dir:
            workdir = Path(tmp_dir)
            env = _build_exec_env(language)
            exec_path = env.get("PATH") or get_augmented_path()
            src_path, compile_cmd, run_cmd = _resolve_commands(spec, workdir, code, exec_path)
            src_path.write_text(code, encoding="utf-8")

            if compile_cmd:
                comp = subprocess.run(
                    compile_cmd,
                    cwd=workdir,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=5.0,
                )
                if comp.returncode != 0:
                    combined_comp = "\n".join(p for p in (comp.stderr, comp.stdout) if p).strip()
                    return True, _parse_compiler_diagnostics(language, combined_comp), combined_comp

            run_proc = subprocess.run(
                run_cmd,
                cwd=workdir,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=2.5,
            )
            combined_run = "\n".join(p for p in (run_proc.stderr, run_proc.stdout) if p).strip()
            if run_proc.returncode != 0:
                rt = _extract_runtime_bugs(language, combined_run)
                if not rt and combined_run:
                    rt = [
                        _bug(
                            "rt-exit",
                            None,
                            "error",
                            "Runtime Error",
                            combined_run.splitlines()[-1][:220],
                            "Fix the failing runtime operation or click Debug with AI.",
                            category="runtime",
                            auto_fixable=True,
                        )
                    ]
                return True, rt, combined_run
            return True, [], combined_run
    except (subprocess.TimeoutExpired, OSError):
        return False, [], ""


_HTML_VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}


class _HtmlBugScanner(HTMLParser):
    """Static validator for HTML5 structure, tag balance, accessibility, and XSS attributes."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[tuple[str, int]] = []
        self.seen_ids: dict[str, int] = {}
        self.has_html_lang = False
        self.in_script = False
        self.script_start_line = 1
        self.script_chunks: list[str] = []
        self.bugs: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        low = tag.lower()
        ln, _ = self.getpos()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if low == "html" and attr_map.get("lang", "").strip():
            self.has_html_lang = True

        if low == "img" and "alt" not in attr_map:
            self.bugs.append(
                _bug(
                    f"html-alt-{len(self.bugs) + 1}",
                    ln,
                    "warning",
                    "Missing Image Alt",
                    "<img> tag is missing an 'alt' attribute for accessibility.",
                    "Add alt=\"description\" to the <img> tag.",
                    category="logic",
                    auto_fixable=True,
                )
            )

        if "id" in attr_map and attr_map["id"].strip():
            elem_id = attr_map["id"].strip()
            if elem_id in self.seen_ids:
                self.bugs.append(
                    _bug(
                        f"html-dup-id-{len(self.bugs) + 1}",
                        ln,
                        "warning",
                        "Duplicate ID",
                        f"Duplicate id=\"{elem_id}\" (already used on line {self.seen_ids[elem_id]}).",
                        "Make every HTML 'id' attribute unique.",
                        category="logic",
                    )
                )
            else:
                self.seen_ids[elem_id] = ln

        for attr_name in ("href", "src"):
            val = attr_map.get(attr_name, "").strip().lower()
            if val.startswith("javascript:"):
                self.bugs.append(
                    _bug(
                        f"html-xss-{len(self.bugs) + 1}",
                        ln,
                        "warning",
                        "Unsafe javascript: URI",
                        f"Using '{attr_name}=\"javascript:...\"' creates XSS / maintenance risks.",
                        "Use a button element with an event listener or href=\"#\" instead.",
                        category="security",
                        auto_fixable=True,
                    )
                )

        if low == "script" and not attr_map.get("src"):
            self.in_script = True
            self.script_start_line = ln
            self.script_chunks = []

        if low not in _HTML_VOID_TAGS:
            self.stack.append((low, ln))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        self.handle_starttag(tag, attrs)
        low = tag.lower()
        if low not in _HTML_VOID_TAGS and self.stack and self.stack[-1][0] == low:
            self.stack.pop()

    def handle_data(self, data: str) -> None:
        if self.in_script:
            self.script_chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        low = tag.lower()
        ln, _ = self.getpos()
        if low == "script" and self.in_script:
            self.in_script = False
            script_src = "".join(self.script_chunks).strip()
            if script_src:
                js_bugs = _analyze_with_compiler("javascript", script_src, "", deep=False)
                for jb in js_bugs:
                    raw_ln = jb.get("line")
                    adj_ln = self.script_start_line + (raw_ln - 1) if isinstance(raw_ln, int) else self.script_start_line
                    self.bugs.append(
                        _bug(
                            f"html-js-{len(self.bugs) + 1}",
                            adj_ln,
                            jb.get("severity", "error"),
                            f"Inline Script {jb.get('kind', 'Error')}",
                            str(jb.get("message", "Syntax error in inline <script>.")),
                            str(jb.get("suggestion", "Fix the JavaScript inside <script>.")),
                            category=str(jb.get("category", "syntax")),
                            auto_fixable=bool(jb.get("auto_fixable", False)),
                        )
                    )

        if low in _HTML_VOID_TAGS:
            return
        if not self.stack:
            self.bugs.append(
                _bug(
                    f"html-orphan-{len(self.bugs) + 1}",
                    ln,
                    "error",
                    "Stray Closing Tag",
                    f"Unexpected closing '</{low}>' with no matching opening '<{low}>'.",
                    f"Remove the stray '</{low}>' tag or add its opening '<{low}>'.",
                    category="syntax",
                    auto_fixable=True,
                )
            )
            return
        if self.stack[-1][0] == low:
            self.stack.pop()
            return
        # Mismatched closing tag: check if tag appears deeper in stack
        matching_idx = next((i for i in range(len(self.stack) - 1, -1, -1) if self.stack[i][0] == low), -1)
        if matching_idx == -1:
            expected_tag, open_ln = self.stack[-1]
            self.bugs.append(
                _bug(
                    f"html-mismatch-{len(self.bugs) + 1}",
                    ln,
                    "error",
                    "Mismatched Closing Tag",
                    f"Found '</{low}>' on line {ln}, expected '</{expected_tag}>' (opened on line {open_ln}).",
                    f"Replace '</{low}>' with '</{expected_tag}>'.",
                    category="syntax",
                    auto_fixable=True,
                )
            )
            self.stack.pop()
        else:
            while len(self.stack) - 1 > matching_idx:
                unclosed_tag, open_ln = self.stack.pop()
                self.bugs.append(
                    _bug(
                        f"html-unclosed-{len(self.bugs) + 1}",
                        open_ln,
                        "error",
                        "Unclosed HTML Tag",
                        f"Opening '<{unclosed_tag}>' on line {open_ln} was never closed before '</{low}>'.",
                        f"Add '</{unclosed_tag}>' before line {ln}.",
                        category="syntax",
                        auto_fixable=True,
                    )
                )
            self.stack.pop()


def _analyze_html(code: str, deep: bool = True) -> list[dict[str, Any]]:
    parser = _HtmlBugScanner()
    parser.feed(code)
    parser.close()
    bugs = list(parser.bugs)

    for unclosed_tag, open_ln in reversed(parser.stack):
        bugs.append(
            _bug(
                f"html-unclosed-{len(bugs) + 1}",
                open_ln,
                "error",
                "Unclosed HTML Tag",
                f"Opening '<{unclosed_tag}>' on line {open_ln} was never closed.",
                f"Add matching '</{unclosed_tag}>' closing tag.",
                category="syntax",
                auto_fixable=True,
            )
        )

    if deep and "<html" in code.lower() and not re.search(r"<!DOCTYPE\s+html", code, re.IGNORECASE):
        bugs.append(
            _bug(
                f"html-doctype-{len(bugs) + 1}",
                1,
                "warning",
                "Missing DOCTYPE",
                "HTML document is missing a '<!DOCTYPE html>' declaration.",
                "Add '<!DOCTYPE html>' at the top of the document.",
                category="style",
                auto_fixable=True,
            )
        )
    return bugs


def _fix_html(code: str, target_lines: Optional[set[int]] = None) -> tuple[str, list[str], int]:
    fixed = code
    changes: list[str] = []
    passes = 1

    # 1) Sanitize javascript: URIs
    next_js_uri = re.sub(r'\b(href|src)\s*=\s*(["\'])\s*javascript:[^"\']*\2', r'\1=\2#\2', fixed, flags=re.IGNORECASE)
    if next_js_uri != fixed:
        fixed = next_js_uri
        changes.append("Replaced unsafe 'javascript:' URI(s) with '#'.")

    # 2) Add alt attribute to <img> tags missing alt
    def _add_alt(match: re.Match[str]) -> str:
        tag_text = match.group(0)
        if re.search(r"\balt\s*=", tag_text, re.IGNORECASE):
            return tag_text
        if tag_text.endswith("/>"):
            return tag_text[:-2].rstrip() + ' alt="Image" />'
        return tag_text[:-1].rstrip() + ' alt="Image">'

    next_alt = re.sub(r"<img\b[^>]*>", _add_alt, fixed, flags=re.IGNORECASE)
    if next_alt != fixed:
        fixed = next_alt
        changes.append("Added missing 'alt' attribute to <img> tag(s).")

    # 3) Add <!DOCTYPE html> if missing on full HTML documents
    if "<html" in fixed.lower() and not re.search(r"<!DOCTYPE\s+html", fixed, re.IGNORECASE):
        fixed = "<!DOCTYPE html>\n" + fixed
        changes.append("Added missing '<!DOCTYPE html>' declaration.")

    # 4) Close unclosed tags & repair mismatched/stray closing tags cleanly
    for _ in range(8):
        passes += 1
        bugs = _analyze_html(fixed, deep=False)
        syntax_bugs = [b for b in bugs if b.get("category") == "syntax"]
        if not syntax_bugs:
            break
        first = syntax_bugs[0]
        kind = first.get("kind")
        ln = first.get("line")
        lines = fixed.splitlines()
        changed_step = False
        if kind == "Stray Closing Tag" and isinstance(ln, int) and 1 <= ln <= len(lines):
            m_tag = re.search(r"</([a-z0-9-]+)>", first.get("message", ""), re.IGNORECASE)
            if m_tag:
                lines[ln - 1] = re.sub(rf"</\s*{re.escape(m_tag.group(1))}\s*>", "", lines[ln - 1], count=1, flags=re.IGNORECASE)
                changes.append(f"Line {ln}: removed stray '</{m_tag.group(1)}>' tag.")
                changed_step = True
        elif kind == "Mismatched Closing Tag" and isinstance(ln, int) and 1 <= ln <= len(lines):
            m_m = re.search(r"Found '</([^>]+)>'.*expected '</([^>]+)>'", first.get("message", ""), re.IGNORECASE)
            if m_m:
                lines[ln - 1] = re.sub(rf"</\s*{re.escape(m_m.group(1))}\s*>", f"</{m_m.group(2)}>", lines[ln - 1], count=1, flags=re.IGNORECASE)
                changes.append(f"Line {ln}: fixed mismatched closing tag '</{m_m.group(1)}>' -> '</{m_m.group(2)}>'.")
                changed_step = True
        elif kind == "Unclosed HTML Tag":
            m_u = re.search(r"Opening '<([^>]+)>'", first.get("message", ""), re.IGNORECASE)
            if m_u:
                tag_name = m_u.group(1)
                insert_idx = next((i for i, l in enumerate(lines) if "</body>" in l.lower() and tag_name not in {"body", "html"}), -1)
                if insert_idx >= 0:
                    lines[insert_idx] = re.sub(
                        r"(</\s*body\s*>)",
                        rf"</{tag_name}>\1",
                        lines[insert_idx],
                        count=1,
                        flags=re.IGNORECASE,
                    )
                else:
                    lines.append(f"</{tag_name}>")
                changes.append(f"Added missing '</{tag_name}>' closing tag.")
                changed_step = True
        if not changed_step:
            break
        fixed = "\n".join(lines) + ("\n" if code.endswith("\n") else "")

    return fixed, changes, passes


def analyze_bugs_local(
    language: str,
    code: str,
    last_output: str = "",
    mode: str = "deep",
    dry_run: bool = True,
) -> dict[str, Any]:
    """Scan code cleanly for every syntax, static, compiler, logic, security, and runtime bug."""
    deep = mode != "standard"
    if not code.strip():
        empty_bug = {
            "id": "empty-code-1",
            "severity": "warning",
            "category": "syntax",
            "kind": "Empty Editor / No Code",
            "line": 1,
            "message": "No source code found in the editor.",
            "suggestion": f"Write some {language} code before running Bug Finder or Debugger.",
            "auto_fixable": False,
        }
        return {
            "language": language,
            "mode": "deep" if deep else "standard",
            "bug_count": 1,
            "clean": False,
            "score": 0,
            "metrics": {
                "errors": 0,
                "warnings": 1,
                "info": 0,
                "auto_fixable": 0,
                "by_category": {"syntax": 1},
            },
            "runtime_checked": False,
            "dry_run_output": "",
            "summary": "No code detected in the editor. Write some code first to scan or debug.",
            "bugs": [empty_bug],
        }

    if language == "python":
        bugs = _analyze_python(code, last_output, deep=deep)
    elif language == "html":
        bugs = _analyze_html(code, deep=deep)
    else:
        bugs = _analyze_with_compiler(language, code, last_output, deep=deep)

    runtime_checked = False
    dry_run_output = ""
    has_blocking_syntax = any(
        b.get("category") == "syntax" or b.get("kind") == "Infinite Loop Risk"
        for b in bugs
    )
    if dry_run and not has_blocking_syntax:
        runtime_checked, rt_found, dry_run_output = _dry_run_runtime_check(language, code)
        for rt in rt_found:
            if not any(b.get("line") == rt.get("line") and b.get("kind") == rt.get("kind") for b in bugs):
                bugs.append(rt)

    _attach_code_snippets(code, bugs)
    score, metrics = _compute_metrics(bugs)
    err_count = metrics["errors"]
    warn_count = metrics["warnings"]
    info_count = metrics["info"]

    if not bugs:
        summary = "No bugs detected — code looks clean and ready to run."
    else:
        parts: list[str] = []
        if err_count:
            parts.append(f"{err_count} error(s)")
        if warn_count:
            parts.append(f"{warn_count} warning(s)")
        if info_count:
            parts.append(f"{info_count} advisory(ies)")
        summary = f"Found {', '.join(parts)}."

    return {
        "language": language,
        "mode": "deep" if deep else "standard",
        "bug_count": len(bugs),
        "clean": len(bugs) == 0,
        "score": score,
        "metrics": metrics,
        "runtime_checked": runtime_checked,
        "dry_run_output": dry_run_output[:1500],
        "summary": summary,
        "bugs": bugs,
    }


def _close_unbalanced_brackets_on_line(line: str) -> str:
    pairs = {"(": ")", "[": "]", "{": "}"}
    closing = {")", "]", "}"}
    stack: list[str] = []
    in_quote: Optional[str] = None
    escaped = False
    for ch in line:
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_quote:
            escaped = True
            continue
        if in_quote:
            if ch == in_quote:
                in_quote = None
            continue
        if ch in ("'", '"'):
            in_quote = ch
        elif ch in pairs:
            stack.append(pairs[ch])
        elif ch in closing and stack and stack[-1] == ch:
            stack.pop()
    suffix = ""
    if in_quote:
        suffix += in_quote
    if stack:
        suffix += "".join(reversed(stack))
    return line + suffix


def _fix_python_syntax_step(code: str) -> tuple[str, list[str]]:
    """Repair the first Python SyntaxError / IndentationError cleanly and report changes."""
    changes: list[str] = []
    try:
        ast.parse(code)
        return code, changes
    except SyntaxError as exc:
        lines = code.splitlines()
        ln = exc.lineno or 0
        idx = ln - 1
        msg = exc.msg or ""
        updated = False

        if 0 <= idx < len(lines):
            line = lines[idx]
            stripped = line.rstrip()

            m_cmp = re.match(r"^(\s*(?:if|elif|while)\s+.+?)\s*(?<![=!<>])=(?!=)\s*(.+)$", stripped)
            if m_cmp and ("cannot assign" in msg or "invalid syntax" in msg):
                lines[idx] = f"{m_cmp.group(1)} == {m_cmp.group(2)}"
                changes.append(f"Line {ln}: replaced '=' assignment with '==' comparison.")
                updated = True
            elif (
                "expected ':'" in msg
                or (
                    re.match(
                        r"^\s*(?:if|elif|else|for|while|def|class|try|except|finally|with)\b",
                        stripped,
                    )
                    and not stripped.rstrip().endswith(":")
                    and "#" not in stripped
                )
            ):
                if not stripped.endswith(":"):
                    lines[idx] = f"{stripped}:"
                    changes.append(f"Line {ln}: added missing ':' at end of statement.")
                    updated = True
            elif isinstance(exc, IndentationError) and idx > 0:
                prev = lines[idx - 1]
                prev_indent = len(prev) - len(prev.lstrip(" "))
                if prev.rstrip().endswith(":"):
                    lines[idx] = (" " * (prev_indent + 4)) + line.lstrip()
                    changes.append(f"Line {ln}: indented block inside control structure.")
                    updated = True

            if not updated and any(
                k in msg
                for k in ("was never closed", "unterminated", "EOL while scanning", "unexpected EOF")
            ):
                target_idx = idx
                if "unexpected EOF" in msg and idx > 0 and not lines[idx].strip():
                    target_idx = idx - 1
                candidate = _close_unbalanced_brackets_on_line(lines[target_idx])
                if candidate != lines[target_idx]:
                    lines[target_idx] = candidate
                    changes.append(f"Line {target_idx + 1}: closed unclosed string or bracket.")
                    updated = True

            if not updated and "unmatched ')'" in msg and stripped.endswith(")"):
                lines[idx] = stripped[:-1]
                changes.append(f"Line {ln}: removed stray unmatched ')'.")
                updated = True

        if not updated and ("expected an indented block" in msg or "unexpected EOF" in msg):
            if lines and lines[-1].rstrip().endswith(":"):
                indent = len(lines[-1]) - len(lines[-1].lstrip(" "))
                lines.append(" " * (indent + 4) + "pass")
                changes.append("Added missing indented 'pass' body for empty block.")
                updated = True

        return "\n".join(lines), changes


def _fix_python_syntax_only(code: str) -> tuple[str, list[str]]:
    changes: list[str] = []
    fixed = code.replace("\t", "    ")
    if fixed != code:
        changes.append("Converted tabs to 4 spaces for consistent Python indentation.")

    py2_lines: list[str] = []
    for raw in fixed.splitlines():
        m_p2 = re.match(r'^(\s*)print\s+(?!\()(.+)$', raw)
        if m_p2 and not m_p2.group(2).strip().startswith("="):
            py2_lines.append(f"{m_p2.group(1)}print({m_p2.group(2).strip()})")
            changes.append("Updated legacy print statement to Python 3 print(...) syntax.")
        else:
            py2_lines.append(raw)
    fixed = "\n".join(py2_lines)

    for _ in range(16):
        next_fixed, step_changes = _fix_python_syntax_step(fixed)
        if not step_changes or next_fixed == fixed:
            break
        fixed = next_fixed
        changes.extend(step_changes)

    return fixed, changes


def _fix_python(
    code: str,
    last_output: str = "",
    target_lines: Optional[set[int]] = None,
    instruction: str = "",
) -> tuple[str, list[str], int]:
    fixed, changes = _fix_python_syntax_only(code)
    passes = 1

    def _line_allowed(ln: Optional[int]) -> bool:
        return not target_lines or ln is None or ln in target_lines

    try:
        tree = ast.parse(fixed)
    except SyntaxError:
        return fixed, changes, passes

    visitor = _PythonSemanticVisitor(fixed.splitlines(), deep=True)
    visitor.visit(tree)

    lines = fixed.splitlines()
    imports_to_add: list[str] = []
    typo_replacements: dict[str, str] = {
        "prnit": "print",
        "pirnt": "print",
        "pritn": "print",
        "ture": "True",
        "flase": "False",
        "none": "None",
    }
    defined_pool = _collect_defined_names_in_node(tree) | _PYTHON_BUILTINS

    # Pass 2: NameError, Identity vs Equality, Bare Except, Mutation During Iteration, Off-by-One, TypeError, KeyError, Unused Imports
    passes += 1
    unused_import_lines: set[int] = set()
    all_bugs = [*visitor.bugs]
    for rt_b in _extract_runtime_bugs("python", last_output):
        rt_base = str(rt_b.get("kind", "")).split(" ", 1)[0]
        if not any(
            b.get("line") == rt_b.get("line") and str(b.get("kind", "")).split(" ", 1)[0] == rt_base
            for b in all_bugs
        ):
            all_bugs.append(rt_b)

    for b in all_bugs:
        ln = b.get("line")
        if not _line_allowed(ln):
            continue
        kind = b["kind"]

        if kind == "NameError":
            m_name = re.search(r"Undefined name '([^']+)'", b["message"])
            if not m_name:
                continue
            undef = m_name.group(1)
            if undef in _PYTHON_COMMON_IMPORTS:
                stmt = _PYTHON_COMMON_IMPORTS[undef]
                if stmt not in imports_to_add and stmt not in fixed:
                    imports_to_add.append(stmt)
                    changes.append(f"Added missing import: {stmt}")
            else:
                repl = typo_replacements.get(undef.lower())
                if not repl:
                    close = difflib.get_close_matches(undef, list(defined_pool), n=1, cutoff=0.75)
                    if close:
                        repl = close[0]
                if repl and ln and 1 <= ln <= len(lines):
                    ln_idx = ln - 1
                    new_line = re.sub(rf"\b{re.escape(undef)}\b", repl, lines[ln_idx])
                    if new_line != lines[ln_idx]:
                        lines[ln_idx] = new_line
                        changes.append(f"Line {ln}: replaced typo '{undef}' with '{repl}'.")
                elif ln and 1 <= ln <= len(lines):
                    indent = len(lines[ln - 1]) - len(lines[ln - 1].lstrip(" "))
                    init_line = (" " * indent) + f"{undef} = 0  # AI Debugger initialized variable"
                    lines.insert(ln - 1, init_line)
                    changes.append(f"Initialized undefined variable '{undef} = 0' before line {ln}.")
                    break

        elif kind == "Identity vs Equality" and ln and 1 <= ln <= len(lines):
            ln_idx = ln - 1
            new_line = re.sub(r"\bis\s+not\b", "!=", lines[ln_idx])
            if new_line == lines[ln_idx]:
                new_line = re.sub(r"\bis\b", "==", new_line)
            if new_line != lines[ln_idx]:
                lines[ln_idx] = new_line
                changes.append(f"Line {ln}: replaced literal 'is' check with value equality ('=='/'!=').")

        elif kind == "Bare Except" and ln and 1 <= ln <= len(lines):
            ln_idx = ln - 1
            new_line = re.sub(r"\bexcept\s*:", "except Exception as err:", lines[ln_idx])
            if new_line != lines[ln_idx]:
                lines[ln_idx] = new_line
                changes.append(f"Line {ln}: narrowed bare 'except:' to 'except Exception as err:'.")

        elif kind == "Mutation During Iteration" and ln and 1 <= ln <= len(lines):
            # Walk back from mutation line to enclosing `for ... in <col>:` line
            for search_idx in range(ln - 1, -1, -1):
                m_for = re.match(r"^(\s*for\s+.+?\s+in\s+)([A-Za-z_]\w*)(\s*:\s*(?:#.*)?)$", lines[search_idx])
                if m_for:
                    lines[search_idx] = f"{m_for.group(1)}list({m_for.group(2)}){m_for.group(3)}"
                    changes.append(f"Line {search_idx + 1}: iterated over 'list({m_for.group(2)})' copy to allow safe mutation.")
                    break

        elif kind == "IndexError (Off-by-One)" and ln and 1 <= ln <= len(lines):
            ln_idx = ln - 1
            new_line = re.sub(r"\[\s*len\(([^)]+)\)\s*\]", r"[len(\1) - 1]", lines[ln_idx])
            if new_line != lines[ln_idx]:
                lines[ln_idx] = new_line
                changes.append(f"Line {ln}: fixed off-by-one '[len(...)]' -> '[len(...) - 1]'.")

        elif kind == "IndexError (Out of Bounds)" and ln and 1 <= ln <= len(lines):
            ln_idx = ln - 1
            m_oob = re.search(r"\b([A-Za-z_]\w*)\[\s*(-?\d+)\s*\]", lines[ln_idx])
            if m_oob and m_oob.group(1) in visitor.seq_lengths:
                seq_n = m_oob.group(1)
                n_len = visitor.seq_lengths[seq_n]
                safe_idx = max(0, n_len - 1) if n_len > 0 else 0
                new_line = re.sub(
                    rf"\b{re.escape(seq_n)}\[\s*{re.escape(m_oob.group(2))}\s*\]",
                    f"{seq_n}[{safe_idx}]",
                    lines[ln_idx],
                    count=1,
                )
                if new_line != lines[ln_idx]:
                    lines[ln_idx] = new_line
                    changes.append(f"Line {ln}: clamped out-of-bounds index on '{seq_n}' to valid index {safe_idx}.")

        elif kind == "KeyError (Missing Key)" and ln and 1 <= ln <= len(lines):
            ln_idx = ln - 1
            new_line = re.sub(
                r"\b([A-Za-z_]\w*)\[(\s*['\"][^'\"]+['\"]\s*)\]",
                r"\1.get(\2)",
                lines[ln_idx],
            )
            if new_line != lines[ln_idx]:
                lines[ln_idx] = new_line
                changes.append(f"Line {ln}: replaced direct dict indexing with safe '.get(...)' lookup.")

        elif kind in {"TypeError", "TypeError (str + number)"} and ln and 1 <= ln <= len(lines):
            ln_idx = ln - 1
            new_line = re.sub(
                r'(["\'][^"\']*["\']\s*\+\s*)(\d+(?:\.\d+)?)',
                r"\1str(\2)",
                lines[ln_idx],
            )
            if new_line == lines[ln_idx]:
                new_line = re.sub(
                    r'(\d+(?:\.\d+)?)(\s*\+\s*["\'][^"\']*["\'])',
                    r"str(\1)\2",
                    new_line,
                )
            if new_line == lines[ln_idx]:
                # Wrap known numeric variable concatenated with string literal
                for vname, vtype in visitor.var_types.items():
                    if vtype in {"int", "float"}:
                        cand = re.sub(
                            rf'(["\'][^"\']*["\']\s*\+\s*)\b({re.escape(vname)})\b(?!\s*\()',
                            r"\1str(\2)",
                            new_line,
                        )
                        if cand != new_line:
                            new_line = cand
                            break
                        cand = re.sub(
                            rf'\b({re.escape(vname)})\b(\s*\+\s*["\'][^"\']*["\'])',
                            r"str(\1)\2",
                            new_line,
                        )
                        if cand != new_line:
                            new_line = cand
                            break
            if new_line == lines[ln_idx] and kind == "TypeError":
                # Runtime TypeError fallback: wrap bare whole identifier added to string literal
                new_line = re.sub(
                    r'(["\'][^"\']*["\']\s*\+\s*)([A-Za-z_]\w*)\b(?!\s*\()',
                    r"\1str(\2)",
                    new_line,
                )
            if new_line != lines[ln_idx]:
                lines[ln_idx] = new_line
                changes.append(f"Line {ln}: wrapped numeric operand in str(...) to avoid TypeError.")

        elif kind == "Unused Variable" and not target_lines and ln and 1 <= ln <= len(lines):
            ln_idx = ln - 1
            m_uv = re.match(r"^(\s*)([A-Za-z_]\w*)(\s*=.*)$", lines[ln_idx])
            if m_uv and not m_uv.group(2).startswith("_"):
                lines[ln_idx] = f"{m_uv.group(1)}_{m_uv.group(2)}{m_uv.group(3)}"
                changes.append(f"Line {ln}: marked unused variable '_{m_uv.group(2)}' cleanly.")

        elif kind == "Unused Import" and ln and 1 <= ln <= len(lines):
            unused_import_lines.add(ln - 1)

    if unused_import_lines:
        lines = [line for i, line in enumerate(lines) if i not in unused_import_lines]
        changes.append(f"Removed {len(unused_import_lines)} unused import line(s).")

    # Pass 3: Mutable Default Repair (AST-guided)
    fixed = "\n".join(lines)
    try:
        tree_mut = ast.parse(fixed)
        lines = fixed.splitlines()
        offset = 0
        for node in ast.walk(tree_mut):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _line_allowed(node.lineno):
                for arg_node, default in zip(
                    node.args.args[-len(node.args.defaults) :] if node.args.defaults else [],
                    node.args.defaults,
                ):
                    if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                        lit = "[]" if isinstance(default, ast.List) else ("{}" if isinstance(default, ast.Dict) else "set()")
                        def_line_idx = node.lineno - 1 + offset
                        if 0 <= def_line_idx < len(lines):
                            replaced = re.sub(
                                rf"\b{re.escape(arg_node.arg)}\s*=\s*(?:\[\s*\]|\{{\s*\}}|set\(\s*\))",
                                f"{arg_node.arg}=None",
                                lines[def_line_idx],
                            )
                            if replaced != lines[def_line_idx] and node.body:
                                lines[def_line_idx] = replaced
                                body_indent = " " * (len(lines[def_line_idx]) - len(lines[def_line_idx].lstrip(" ")) + 4)
                                lines.insert(def_line_idx + 1, f"{body_indent}if {arg_node.arg} is None: {arg_node.arg} = {lit}")
                                offset += 1
                                changes.append(
                                    f"Line {node.lineno}: replaced mutable default '{arg_node.arg}={lit}' with None guard."
                                )
        passes += 1
    except SyntaxError:
        pass

    # Pass 4: ZeroDivisionError / Unreachable Code cleanup
    if "ZeroDivisionError" in (last_output or "") or any(b["kind"] == "ZeroDivisionError" for b in visitor.bugs):
        new_lines: list[str] = []
        for idx, line in enumerate(lines):
            replaced = re.sub(r"(/\s*)0(\b)", r"\g<1>1", line)
            if replaced == line:
                # Guard division by variable flagged as zero divisor
                for zname, is_z in visitor.zero_vars.items():
                    if is_z and re.search(rf"/\s*\b{re.escape(zname)}\b", line):
                        replaced = re.sub(
                            rf"(/\s*)\b({re.escape(zname)})\b",
                            rf"/ (\2 if \2 != 0 else 1)",
                            line,
                        )
                        break
            if replaced != line:
                changes.append(f"Line {idx + 1}: guarded zero divisor to prevent ZeroDivisionError.")
            new_lines.append(replaced)
        lines = new_lines

    if not target_lines:
        unreach_lines = {
            int(b["line"]) - 1
            for b in visitor.bugs
            if b.get("kind") == "Unreachable Code" and isinstance(b.get("line"), int)
        }
        if unreach_lines:
            lines = [line for idx, line in enumerate(lines) if idx not in unreach_lines]
            changes.append(f"Removed {len(unreach_lines)} unreachable dead statement(s).")

    if "zero" in instruction.lower() or "division" in instruction.lower():
        new_lines = []
        for idx, line in enumerate(lines):
            replaced = re.sub(r"(/\s*)0(\b)", r"\g<1>1", line)
            if replaced != line:
                changes.append(f"Line {idx + 1}: guarded zero divisor per instruction.")
            new_lines.append(replaced)
        lines = new_lines

    if not changes:
        return code, [], passes

    fixed = "\n".join(lines)
    if imports_to_add:
        fixed = "\n".join(imports_to_add) + "\n" + fixed
    if code.endswith("\n") and not fixed.endswith("\n"):
        fixed += "\n"

    return fixed, changes, passes


def _fix_brace_and_semicolon_language(
    language: str,
    code: str,
    target_lines: Optional[set[int]] = None,
) -> tuple[str, list[str], int]:
    changes: list[str] = []
    fixed = code
    passes = 1

    # 1) Language-specific headers / boilerplate
    if language in {"cpp", "c"}:
        if language == "cpp":
            needed_headers: list[str] = []
            if re.search(r"\b(cout|cin|endl|cerr)\b", fixed) and "#include <iostream>" not in fixed and "#include <bits/stdc++.h>" not in fixed:
                needed_headers.append("#include <iostream>")
            if re.search(r"\bvector\s*<", fixed) and "#include <vector>" not in fixed and "#include <bits/stdc++.h>" not in fixed:
                needed_headers.append("#include <vector>")
            if re.search(r"\bstring\b", fixed) and "#include <string>" not in fixed and "#include <bits/stdc++.h>" not in fixed:
                needed_headers.append("#include <string>")
            if re.search(r"\b(sort|reverse|max_element|min_element)\b", fixed) and "#include <algorithm>" not in fixed and "#include <bits/stdc++.h>" not in fixed:
                needed_headers.append("#include <algorithm>")
            if needed_headers:
                fixed = "\n".join(needed_headers) + "\n" + fixed
                changes.append(f"Added missing C++ header(s): {', '.join(needed_headers)}.")
            if re.search(r"(?<!std::)\b(cout|cin|endl|vector|string)\b", fixed) and "using namespace std;" not in fixed:
                lines = fixed.splitlines()
                insert_at = 0
                for idx, line in enumerate(lines):
                    if line.strip().startswith("#include"):
                        insert_at = idx + 1
                lines.insert(insert_at, "using namespace std;")
                fixed = "\n".join(lines)
                changes.append("Added 'using namespace std;' for standard library symbols.")
        else:
            if re.search(r"\b(printf|scanf|puts|fgets)\b", fixed) and "#include <stdio.h>" not in fixed:
                fixed = "#include <stdio.h>\n" + fixed
                changes.append("Added '#include <stdio.h>'.")
            if re.search(r"\b(sqrt|pow|sin|cos|abs|ceil|floor)\b", fixed) and "#include <math.h>" not in fixed:
                fixed = "#include <math.h>\n" + fixed
                changes.append("Added '#include <math.h>'.")

        if re.search(r"\bvoid\s+main\s*\(", fixed):
            fixed = re.sub(r"\bvoid\s+main\s*\(", "int main(", fixed)
            changes.append("Changed 'void main()' to standard 'int main()'.")

    elif language == "java":
        if re.search(r"\b(Scanner|ArrayList|List|HashMap|Map|Arrays|Set|Collections)\b", fixed) and "import java.util" not in fixed:
            fixed = "import java.util.*;\n" + fixed
            changes.append("Added 'import java.util.*;' for collection/utility classes.")

    elif language == "go":
        if "package " not in fixed:
            fixed = "package main\n" + fixed
            changes.append("Added missing 'package main' declaration.")
        if re.search(r"\bfmt\.", fixed) and '"fmt"' not in fixed:
            lines = fixed.splitlines()
            pkg_idx = next((i + 1 for i, ln in enumerate(lines) if ln.strip().startswith("package ")), 0)
            lines.insert(pkg_idx, 'import "fmt"')
            fixed = "\n".join(lines)
            changes.append('Added missing \'import "fmt"\'.')

    elif language == "php":
        if "<?php" not in fixed:
            fixed = "<?php\n" + fixed
            changes.append("Added missing '<?php' opening tag.")

    elif language == "rust":
        if "println(" in fixed:
            fixed = re.sub(r"\bprintln\s*\(", "println!(", fixed)
            changes.append("Fixed Rust macro syntax 'println(' -> 'println!('.")

    elif language in {"javascript", "typescript"}:
        typos = [
            (r"\bconsol\.log\b", "console.log", "Fixed typo 'consol.log' -> 'console.log'."),
            (r"\bconsole\.lg\b", "console.log", "Fixed typo 'console.lg' -> 'console.log'."),
            (r"\bfucntion\b", "function", "Fixed typo 'fucntion' -> 'function'."),
            (r"\bcosnt\b", "const", "Fixed typo 'cosnt' -> 'const'."),
            (r"\bretrun\b", "return", "Fixed typo 'retrun' -> 'return'."),
        ]
        for pattern, repl, desc in typos:
            next_code = re.sub(pattern, repl, fixed)
            if next_code != fixed:
                fixed = next_code
                changes.append(desc)

    # 2) Logic repairs: assignment in if/while conditions & off-by-one loop bounds
    lines = fixed.splitlines()
    for idx, line in enumerate(lines):
        if target_lines and (idx + 1) not in target_lines:
            continue
        if language in {"cpp", "c", "java", "javascript", "typescript", "php"}:
            m_cond = re.match(r"^(\s*(?:if|while)\s*\([^)=!<>]+?)\s*(?<![=!<>])=(?!=)\s*([^)]+\).*)$", line)
            if m_cond:
                lines[idx] = f"{m_cond.group(1)} == {m_cond.group(2)}"
                changes.append(f"Line {idx + 1}: replaced '=' with '==' inside condition.")
        if language in {"cpp", "java", "javascript", "typescript"}:
            m_obo = re.sub(
                r"(for\s*\([^;]*;\s*[A-Za-z_]\w*\s*)<=(\s*[A-Za-z_]\w*(?:\.length|\.size\(\)))",
                r"\1<\2",
                lines[idx],
            )
            if m_obo != lines[idx]:
                lines[idx] = m_obo
                changes.append(f"Line {idx + 1}: fixed off-by-one '<=' loop bound to '<'.")
    fixed = "\n".join(lines)

    # 3) Compiler-driven multi-pass repair (up to 12 passes)
    for _ in range(12):
        passes += 1
        bug_list = _analyze_with_compiler(language, fixed, "", deep=False)
        if not bug_list:
            break
        changed_this_pass = False
        lines = fixed.splitlines()
        for b in bug_list:
            ln = b.get("line")
            msg = _normalize_diag_quotes(b.get("message", "")).lower()
            if ln and 1 <= ln <= len(lines) and ("expected ';'" in msg or "missing ';'" in msg):
                target_idx = ln - 1
                if (
                    target_idx > 0
                    and lines[target_idx].strip().startswith(("}", "return", "std::", "printf", "cout"))
                    and not lines[target_idx - 1].rstrip().endswith((";", "{", "}", ":"))
                    and not lines[target_idx - 1].strip().startswith(("#", "//"))
                ):
                    target_idx -= 1
                stripped = lines[target_idx].rstrip()
                if stripped and not stripped.endswith((";", "{", "}", ":")):
                    lines[target_idx] = stripped + ";"
                    changes.append(f"Line {target_idx + 1}: added missing ';'.")
                    changed_this_pass = True
                    break
            if language == "go" and "imported and not used" in msg:
                m_imp = re.search(r'"([^"]+)"', b.get("message", ""))
                if m_imp:
                    pkg_lit = m_imp.group(1)
                    lines = [l for l in lines if l.strip() != f'import "{pkg_lit}"']
                    changes.append(f'Removed unused Go import "{pkg_lit}".')
                    changed_this_pass = True
                    break
        if not changed_this_pass:
            break
        fixed = "\n".join(lines)

    # 4) Balance trailing unclosed curly braces cleanly
    open_braces = fixed.count("{") - fixed.count("}")
    if open_braces > 0 and language in {"cpp", "c", "java", "javascript", "typescript", "go", "rust", "php"}:
        fixed = fixed.rstrip() + ("\n}" * open_braces) + "\n"
        changes.append(f"Added {open_braces} missing closing '}}' brace(s).")

    return fixed, changes, passes


def _build_diff_metadata(original: str, updated: str) -> tuple[list[dict[str, Any]], list[int]]:
    """Build compact unified diff hunks and 1-based changed line numbers in updated code."""
    old_lines = original.splitlines()
    new_lines = updated.splitlines()
    hunks: list[dict[str, Any]] = []
    changed_lines: list[int] = []

    raw_diff = list(
        difflib.unified_diff(old_lines, new_lines, fromfile="before", tofile="after", lineterm="", n=2)
    )
    old_no = 0
    new_no = 0
    for row in raw_diff[2:]:
        if row.startswith("@@"):
            m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", row)
            if m:
                old_no = int(m.group(1))
                new_no = int(m.group(2))
            hunks.append({"type": "hunk", "text": row})
        elif row.startswith("-"):
            hunks.append({"type": "del", "old_line": old_no, "text": row[1:]})
            old_no += 1
        elif row.startswith("+"):
            hunks.append({"type": "add", "new_line": new_no, "text": row[1:]})
            changed_lines.append(new_no)
            new_no += 1
        elif row.startswith(" "):
            hunks.append({"type": "ctx", "old_line": old_no, "new_line": new_no, "text": row[1:]})
            old_no += 1
            new_no += 1

    return hunks[:80], changed_lines


async def _try_llm_debug(
    language: str,
    code: str,
    last_output: str,
    bugs: list[dict[str, Any]],
    mode: str = "deep",
    instruction: str = "",
) -> Optional[dict[str, Any]]:
    """Use configured OpenAI-compatible or Gemini API if present in env."""
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not openai_key and not gemini_key:
        return None

    lang_name = LANGUAGES[language].name if language in LANGUAGES else language
    extra = f"\nUser debugging focus: {instruction.strip()}\n" if instruction.strip() else ""
    prompt = (
        f"Perform {mode} debugging and fix all bugs in this {lang_name} code while preserving intent.{extra} "
        "Return strict JSON with keys: fixed_code (string), explanation (string), changes (array of short strings).\n\n"
        f"Detected bugs:\n{json.dumps(bugs)}\n\n"
        f"Last execution output:\n{last_output[:1500]}\n\n"
        f"Code:\n```{language}\n{code}\n```"
    )
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if openai_key:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {openai_key}"},
                    json={
                        "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                        "response_format": {"type": "json_object"},
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                if resp.status_code == 200:
                    content = resp.json()["choices"][0]["message"]["content"]
                    parsed = json.loads(content)
                    if isinstance(parsed.get("fixed_code"), str):
                        return parsed
            elif gemini_key:
                model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
                resp = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}",
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    },
                )
                if resp.status_code == 200:
                    text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = json.loads(text)
                    if isinstance(parsed.get("fixed_code"), str):
                        return parsed
    except Exception:
        return None
    return None


async def analyze_bugs(
    language: str,
    code: str,
    last_output: str = "",
    mode: str = "deep",
    dry_run: bool = True,
) -> dict[str, Any]:
    """Run non-blocking Bug Finder analysis."""
    return await asyncio.to_thread(analyze_bugs_local, language, code, last_output, mode, dry_run)


async def ai_debug_code(
    language: str,
    code: str,
    last_output: str = "",
    mode: str = "deep",
    instruction: str = "",
    bug_ids: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Debug and auto-repair every problem using external LLM (if configured) + iterative convergence loop."""
    if not code.strip():
        empty_scan = analyze_bugs_local(language, code, last_output, mode=mode, dry_run=False)
        return {
            "fixed": False,
            "fixed_code": code,
            "explanation": "No code detected in the editor. Write your program first, then click Debug with AI.",
            "changes": [],
            "diff_hunks": [],
            "changed_lines": [],
            "passes": 0,
            "confidence": "high",
            "verified_clean": False,
            "score_before": 0,
            "score_after": 0,
            "remaining_bugs": empty_scan["bugs"],
            "remaining_count": empty_scan["bug_count"],
            "clean": False,
        }

    initial_scan = await analyze_bugs(language, code, last_output, mode=mode, dry_run=True)
    selected_bugs = initial_scan["bugs"]
    target_lines: Optional[set[int]] = None
    if bug_ids:
        wanted = set(bug_ids)
        selected_bugs = [b for b in initial_scan["bugs"] if b.get("id") in wanted] or initial_scan["bugs"]
        line_nums = {int(b["line"]) for b in selected_bugs if isinstance(b.get("line"), int)}
        if line_nums:
            target_lines = line_nums

    fixed_code = code
    all_changes: list[str] = []
    total_passes = 0
    llm_explanation: Optional[str] = None
    current_output_ctx = last_output or initial_scan.get("dry_run_output", "")

    llm_result = await _try_llm_debug(
        language,
        fixed_code,
        current_output_ctx,
        selected_bugs,
        mode=mode,
        instruction=instruction,
    )
    if llm_result:
        fixed_code = llm_result["fixed_code"]
        llm_explanation = str(llm_result.get("explanation") or "Code debugged with AI.")
        all_changes.extend(str(c) for c in llm_result.get("changes", [])[:8])
        total_passes += 1

    # Multi-round convergence loop: keep scanning (including dry-run) & fixing until clean or stable
    max_rounds = 1 if target_lines else 4
    for round_idx in range(max_rounds):
        pre_round = fixed_code
        if language == "python":
            fixed_code, step_changes, step_passes = await asyncio.to_thread(
                _fix_python,
                fixed_code,
                current_output_ctx,
                target_lines if round_idx == 0 else None,
                instruction,
            )
        elif language == "html":
            fixed_code, step_changes, step_passes = await asyncio.to_thread(
                _fix_html,
                fixed_code,
                target_lines if round_idx == 0 else None,
            )
        else:
            fixed_code, step_changes, step_passes = await asyncio.to_thread(
                _fix_brace_and_semicolon_language,
                language,
                fixed_code,
                target_lines if round_idx == 0 else None,
            )
        total_passes += step_passes
        for chg in step_changes:
            if chg not in all_changes:
                all_changes.append(chg)

        if target_lines:
            break

        check_scan = await analyze_bugs(language, fixed_code, "", mode=mode, dry_run=True)
        if check_scan["clean"]:
            break
        current_output_ctx = check_scan.get("dry_run_output", "") or current_output_ctx
        if fixed_code == pre_round and not step_changes:
            break

    after_scan = await analyze_bugs(language, fixed_code, "", mode=mode, dry_run=True)
    explanation = llm_explanation or (
        f"AI Debugger ran {total_passes} verification pass(es) and repaired {len(all_changes)} issue(s)."
        if all_changes
        else "Analyzed code with AI Debugger; no automatic edits were required."
    )
    diff_hunks, changed_lines = _build_diff_metadata(code, fixed_code)
    confidence = "high" if after_scan["clean"] else ("medium" if after_scan["metrics"]["errors"] == 0 else "low")

    return {
        "fixed": fixed_code != code,
        "fixed_code": fixed_code,
        "explanation": explanation,
        "changes": all_changes[:20],
        "diff_hunks": diff_hunks,
        "changed_lines": changed_lines,
        "passes": total_passes,
        "confidence": confidence,
        "verified_clean": after_scan["clean"],
        "score_before": initial_scan["score"],
        "score_after": after_scan["score"],
        "remaining_bugs": after_scan["bugs"],
        "remaining_count": after_scan["bug_count"],
        "clean": after_scan["clean"],
    }
