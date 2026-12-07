import { loader } from "@monaco-editor/react";
import * as monaco from "monaco-editor";
import editorWorker from "monaco-editor/esm/vs/editor/editor.worker?worker";
import cssWorker from "monaco-editor/esm/vs/language/css/css.worker?worker";
import htmlWorker from "monaco-editor/esm/vs/language/html/html.worker?worker";
import jsonWorker from "monaco-editor/esm/vs/language/json/json.worker?worker";
import tsWorker from "monaco-editor/esm/vs/language/typescript/ts.worker?worker";
import type { ThemeMode } from "./types";

const globalScope = self as unknown as {
  MonacoEnvironment?: {
    getWorker: (workerId: string, label: string) => Worker;
  };
};

if (!globalScope.MonacoEnvironment) {
  globalScope.MonacoEnvironment = {
    getWorker(_workerId: string, label: string) {
      if (label === "json") return new jsonWorker();
      if (label === "css" || label === "scss" || label === "less") return new cssWorker();
      if (label === "html" || label === "handlebars" || label === "razor") return new htmlWorker();
      if (label === "typescript" || label === "javascript") return new tsWorker();
      return new editorWorker();
    },
  };
}

let themesInitialized = false;
const warmedLanguages = new Set<string>();

export const RAY_LANGUAGE_TO_MONACO: Record<string, string> = {
  python: "python",
  cpp: "cpp",
  c: "c",
  java: "java",
  javascript: "javascript",
  typescript: "typescript",
  bash: "shell",
  go: "go",
  rust: "rust",
  ruby: "ruby",
  php: "php",
  html: "html",
};

export function resolveMonacoLanguageId(languageOrMonacoId?: string | null): string {
  const raw = (languageOrMonacoId || "python").trim().toLowerCase();
  return RAY_LANGUAGE_TO_MONACO[raw] ?? raw;
}

export function getMonacoThemeName(theme: ThemeMode): "ray-vibrant-dark" | "ray-vibrant-light" {
  return theme === "light" ? "ray-vibrant-light" : "ray-vibrant-dark";
}

export function defineVibrantThemes(monacoInstance: typeof monaco = monaco): void {
  monacoInstance.editor.defineTheme("ray-vibrant-dark", {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "", foreground: "e2e8f0" },
      { token: "comment", foreground: "6a9955", fontStyle: "italic" },
      { token: "comment.doc", foreground: "7fb868", fontStyle: "italic" },
      { token: "keyword", foreground: "569cd6", fontStyle: "bold" },
      { token: "keyword.flow", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.control", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.directive", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.directive.include", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.if", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.else", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.for", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.while", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.return", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.switch", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.case", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.break", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.continue", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.try", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.catch", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.throw", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.import", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.export", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.from", foreground: "c586c0", fontStyle: "bold" },
      { token: "keyword.operator", foreground: "569cd6" },
      { token: "storage", foreground: "569cd6", fontStyle: "bold" },
      { token: "storage.type", foreground: "4ec9b0" },
      { token: "string", foreground: "ce9178" },
      { token: "string.include", foreground: "ce9178" },
      { token: "string.escape", foreground: "d7ba7d" },
      { token: "string.key.json", foreground: "9cdcfe" },
      { token: "string.value.json", foreground: "ce9178" },
      { token: "string.invalid", foreground: "f44747" },
      { token: "regexp", foreground: "d16969" },
      { token: "number", foreground: "b5cea8" },
      { token: "number.float", foreground: "b5cea8" },
      { token: "number.hex", foreground: "b5cea8" },
      { token: "type", foreground: "4ec9b0" },
      { token: "type.identifier", foreground: "4ec9b0" },
      { token: "support.type", foreground: "4ec9b0" },
      { token: "predefined", foreground: "dcdcaa" },
      { token: "support.function", foreground: "dcdcaa" },
      { token: "entity.name.function", foreground: "dcdcaa" },
      { token: "tag", foreground: "dcdcaa" },
      { token: "metatag", foreground: "c586c0" },
      { token: "annotation", foreground: "dcdcaa" },
      { token: "decorator", foreground: "dcdcaa" },
      { token: "attribute.name", foreground: "9cdcfe" },
      { token: "attribute.value", foreground: "ce9178" },
      { token: "variable", foreground: "9cdcfe" },
      { token: "variable.predefined", foreground: "4fc1ff" },
      { token: "constant", foreground: "4fc1ff", fontStyle: "bold" },
      { token: "identifier", foreground: "9cdcfe" },
      { token: "operator", foreground: "d4d4d4" },
      { token: "delimiter", foreground: "cbd5e1" },
      { token: "invalid", foreground: "f44747" },
    ],
    colors: {
      "editor.background": "#00000000",
      "editorGutter.background": "#00000000",
      "editor.foreground": "#e2e8f0",
      "editor.lineHighlightBackground": "#38bdf818",
      "editor.lineHighlightBorder": "#38bdf826",
      "editorLineNumber.foreground": "#64748b",
      "editorLineNumber.activeForeground": "#38bdf8",
      "editorCursor.foreground": "#22d3ee",
      "editor.selectionBackground": "#264f78aa",
      "editorBracketHighlight.foreground1": "#ffd700",
      "editorBracketHighlight.foreground2": "#da70d6",
      "editorBracketHighlight.foreground3": "#179fff",
    },
  });

  monacoInstance.editor.defineTheme("ray-vibrant-light", {
    base: "vs",
    inherit: true,
    rules: [
      { token: "", foreground: "1e293b" },
      { token: "comment", foreground: "008000", fontStyle: "italic" },
      { token: "comment.doc", foreground: "008000", fontStyle: "italic" },
      { token: "keyword", foreground: "0000ff", fontStyle: "bold" },
      { token: "keyword.flow", foreground: "af00db", fontStyle: "bold" },
      { token: "keyword.control", foreground: "af00db", fontStyle: "bold" },
      { token: "keyword.directive", foreground: "af00db", fontStyle: "bold" },
      { token: "keyword.directive.include", foreground: "af00db", fontStyle: "bold" },
      { token: "keyword.if", foreground: "af00db", fontStyle: "bold" },
      { token: "keyword.else", foreground: "af00db", fontStyle: "bold" },
      { token: "keyword.for", foreground: "af00db", fontStyle: "bold" },
      { token: "keyword.while", foreground: "af00db", fontStyle: "bold" },
      { token: "keyword.return", foreground: "af00db", fontStyle: "bold" },
      { token: "keyword.import", foreground: "af00db", fontStyle: "bold" },
      { token: "keyword.operator", foreground: "0000ff" },
      { token: "storage", foreground: "0000ff", fontStyle: "bold" },
      { token: "storage.type", foreground: "267f99" },
      { token: "string", foreground: "a31515" },
      { token: "string.include", foreground: "a31515" },
      { token: "string.escape", foreground: "ee0000" },
      { token: "string.key.json", foreground: "0451a5" },
      { token: "string.value.json", foreground: "a31515" },
      { token: "regexp", foreground: "811f3f" },
      { token: "number", foreground: "098658" },
      { token: "number.float", foreground: "098658" },
      { token: "number.hex", foreground: "098658" },
      { token: "type", foreground: "267f99" },
      { token: "type.identifier", foreground: "267f99" },
      { token: "support.type", foreground: "267f99" },
      { token: "predefined", foreground: "795e26" },
      { token: "support.function", foreground: "795e26" },
      { token: "entity.name.function", foreground: "795e26" },
      { token: "tag", foreground: "795e26" },
      { token: "metatag", foreground: "af00db" },
      { token: "annotation", foreground: "795e26" },
      { token: "decorator", foreground: "795e26" },
      { token: "attribute.name", foreground: "e50000" },
      { token: "attribute.value", foreground: "0451a5" },
      { token: "variable", foreground: "001080" },
      { token: "constant", foreground: "0070c1", fontStyle: "bold" },
      { token: "identifier", foreground: "001080" },
      { token: "operator", foreground: "334155" },
      { token: "delimiter", foreground: "334155" },
      { token: "invalid", foreground: "cd3131" },
    ],
    colors: {
      "editor.background": "#00000000",
      "editorGutter.background": "#00000000",
      "editor.foreground": "#1e293b",
      "editor.lineHighlightBackground": "#0284c714",
      "editor.lineHighlightBorder": "#0284c726",
      "editorLineNumber.foreground": "#94a3b8",
      "editorLineNumber.activeForeground": "#0284c7",
      "editorCursor.foreground": "#0284c7",
      "editor.selectionBackground": "#add6ff88",
      "editorBracketHighlight.foreground1": "#0431fa",
      "editorBracketHighlight.foreground2": "#319331",
      "editorBracketHighlight.foreground3": "#7b3814",
    },
  });

  themesInitialized = true;
}

export function ensureMonacoReady(): void {
  loader.config({ monaco });
  if (!themesInitialized) {
    defineVibrantThemes(monaco);
  }
}

export function syncMonacoTheme(theme: ThemeMode): void {
  ensureMonacoReady();
  monaco.editor.setTheme(getMonacoThemeName(theme));
}

export async function warmUpMonacoLanguage(languageId: string): Promise<void> {
  ensureMonacoReady();
  const monacoId = resolveMonacoLanguageId(languageId);
  if (warmedLanguages.has(monacoId)) return;
  warmedLanguages.add(monacoId);
  try {
    await monaco.editor.colorize("", monacoId, { tabSize: 4 });
  } catch {
    // Ignore colorize warmup failure for unregistered custom IDs.
  }
}

ensureMonacoReady();

export { monaco };
