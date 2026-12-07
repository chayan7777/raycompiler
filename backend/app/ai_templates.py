"""Structured multi-language code synthesis helpers for Ray AI Coder."""

from __future__ import annotations

import json
import re
from typing import Optional


def _c_str(text: str) -> str:
    return json.dumps(text)


def extract_number(prompt: str, default: int) -> int:
    match = re.search(r"\b(\d{1,4})\b", prompt)
    if not match:
        return default
    return max(1, min(int(match.group(1)), 1000))


def detect_wants_input(lower: str) -> bool:
    return bool(
        re.search(
            r"\b(user[\s-]*input|take\s+(?:a\s+)?(?:user\s+)?input|from\s+(?:the\s+)?user|read\s+(?:a\s+)?input|"
            r"ask\s+(?:the\s+)?user|input\s+from|using\s+input|with\s+input|"
            r"input\s+(?:a|an|two|2|three|3|multiple|name|age|number|numbers|string|text|value|values|array|list)|"
            r"enter\s+(?:a|an|two|2|name|age|number|numbers|text)|interactive|scanner|cin\b|scanf\b|stdin\b|"
            r"readline\b|prompt\s+user|get\s+input|accept\s+input)\b",
            lower,
        )
    )


def detect_input_profile(lower: str) -> str:
    """Identify the kind of interactive user input requested."""
    if any(k in lower for k in ("username", "password", "login", "auth")):
        return "login"
    if "student" in lower or "marks" in lower or "score" in lower:
        return "student_details"
    if re.search(r"\bname\b", lower) and re.search(r"\bage\b", lower):
        return "name_age"
    if re.search(r"\b(name|greet)\b", lower):
        return "name_only"
    if any(k in lower for k in ("three number", "3 number", "largest of 3", "max of 3", "smallest of 3")):
        return "three_numbers"
    if any(k in lower for k in ("two number", "2 number", "two int", "2 int", "a and b", "x and y")):
        return "two_numbers"
    if any(k in lower for k in ("array", "list", "elements", "multiple numbers")):
        return "number_list"
    if any(k in lower for k in ("string", "word", "sentence", "text", "phrase", "character")):
        return "text"
    if any(k in lower for k in ("number", "integer", "float", "digit")):
        return "single_number"
    return "general"


def build_user_input_program(language: str, lower: str, prompt: str) -> tuple[str, str]:
    """Generate an idiomatic interactive user-input program in the selected language."""
    profile = detect_input_profile(lower)
    has_add = bool(re.search(r"\b(add|addition|sum|plus|total)\b", lower))
    has_sub = bool(re.search(r"\b(subtract|subtraction|difference|minus)\b", lower))
    has_mul = bool(re.search(r"\b(multiply|multiplication|product)\b", lower))
    has_div = bool(re.search(r"\b(divide|division|quotient)\b", lower))
    has_avg = bool(re.search(r"\b(average|mean)\b", lower))
    has_max = bool(re.search(r"\b(largest|biggest|greatest|maximum|max)\b", lower))
    has_min = bool(re.search(r"\b(smallest|minimum|min)\b", lower))
    has_even_odd = bool(re.search(r"\b(even|odd)\b", lower))
    ops_count = sum(1 for flag in (has_add, has_sub, has_mul, has_div) if flag)

    if language == "python":
        if profile == "student_details":
            return (
                "name = input('Enter student name: ').strip() or 'Student'\n"
                "age = int(input('Enter age: '))\n"
                "marks = [float(x) for x in input('Enter subject marks separated by spaces: ').split()]\n"
                "avg = sum(marks) / len(marks) if marks else 0.0\n"
                "grade = 'A' if avg >= 90 else 'B' if avg >= 75 else 'C' if avg >= 60 else 'D'\n"
                "print(f'\\nStudent: {name} (Age {age})')\n"
                "print(f'Average Marks: {avg:.2f} | Grade: {grade}')\n",
                "Generated interactive Python student input and grade summary program.",
            )
        if profile == "login":
            return (
                "username = input('Enter username: ').strip()\n"
                "password = input('Enter password: ').strip()\n\n"
                "if len(username) < 3:\n"
                "    print('Username must be at least 3 characters.')\n"
                "elif len(password) < 6:\n"
                "    print('Password must be at least 6 characters.')\n"
                "else:\n"
                "    print(f'Welcome, {username}! Credentials accepted.')\n",
                "Generated interactive Python login input validation program.",
            )
        if profile == "name_age":
            return (
                "name = input('Enter your name: ').strip()\n"
                "age = int(input('Enter your age: '))\n"
                "print(f'Hello, {name}! You are {age} years old.')\n",
                "Generated interactive Python program taking user's name and age.",
            )
        if profile == "name_only":
            return (
                "name = input('Enter your name: ').strip()\n"
                "print(f'Hello, {name}!')\n",
                "Generated interactive Python name input program.",
            )
        if profile == "three_numbers":
            lines = [
                "a = float(input('Enter first number: '))",
                "b = float(input('Enter second number: '))",
                "c = float(input('Enter third number: '))",
            ]
            if has_max and not has_min:
                lines.append("print(f'Largest: {max(a, b, c):g}')")
            elif has_min and not has_max:
                lines.append("print(f'Smallest: {min(a, b, c):g}')")
            elif has_avg and not has_add:
                lines.append("print(f'Average: {(a + b + c) / 3:g}')")
            else:
                lines.append("print(f'Sum: {a + b + c:g}')")
            return "\n".join(lines) + "\n", "Generated interactive Python three-number input program."
        if profile == "two_numbers" or ops_count > 0:
            lines = [
                "a = float(input('Enter first number: '))",
                "b = float(input('Enter second number: '))",
            ]
            if has_max and not (ops_count or has_min):
                lines.append("print(f'Largest: {max(a, b):g}')")
            elif has_min and not (ops_count or has_max):
                lines.append("print(f'Smallest: {min(a, b):g}')")
            elif ops_count == 1 and has_add:
                lines.append("print(f'Sum: {a + b:g}')")
            elif ops_count == 1 and has_sub:
                lines.append("print(f'Difference: {a - b:g}')")
            elif ops_count == 1 and has_mul:
                lines.append("print(f'Product: {a * b:g}')")
            elif ops_count == 1 and has_div:
                lines.append("print(f'Quotient: {a / b:g}' if b != 0 else 'Cannot divide by zero')")
            elif has_avg and ops_count == 0:
                lines.append("print(f'Average: {(a + b) / 2:g}')")
            else:
                if has_add or ops_count == 0:
                    lines.append("print(f'Sum: {a + b:g}')")
                if has_sub or (ops_count > 1):
                    lines.append("print(f'Difference: {a - b:g}')")
                if has_mul or (ops_count > 1):
                    lines.append("print(f'Product: {a * b:g}')")
                if has_div or (ops_count > 1):
                    lines.append("print(f'Quotient: {a / b:g}' if b != 0 else 'Cannot divide by zero')")
            return "\n".join(lines) + "\n", "Generated interactive Python two-number input program."
        if profile == "number_list" or has_avg:
            return (
                "raw = input('Enter numbers separated by spaces: ').strip()\n"
                "nums = [float(item) for item in raw.replace(',', ' ').split()]\n"
                "if not nums:\n"
                "    print('No numbers entered.')\n"
                "else:\n"
                "    print('Count:', len(nums))\n"
                "    print('Sum:', sum(nums))\n"
                "    print('Average:', round(sum(nums) / len(nums), 2))\n",
                "Generated interactive Python program reading a list of numbers from user.",
            )
        if profile == "text":
            return (
                "text = input('Enter text: ')\n"
                "print('You entered:', text)\n",
                "Generated interactive Python text input program.",
            )
        if has_even_odd:
            return (
                "num = int(input('Enter an integer: '))\n"
                "print(f'{num} is {\"Even\" if num % 2 == 0 else \"Odd\"}')\n",
                "Generated interactive Python even/odd user input checker.",
            )
        if profile == "single_number":
            return (
                "num = float(input('Enter a number: '))\n"
                "print(f'You entered: {num:g}')\n",
                "Generated interactive Python number input program.",
            )
        return (
            "user_input = input('Enter your input: ')\n"
            "print('You entered:', user_input)\n",
            "Generated clean Python user input program.",
        )

    if language == "cpp":
        if profile == "name_age":
            return (
                "#include <iostream>\n#include <string>\nusing namespace std;\n\n"
                "int main() {\n"
                "    string name;\n"
                "    int age = 0;\n"
                "    cout << \"Enter your name: \";\n"
                "    getline(cin >> ws, name);\n"
                "    cout << \"Enter your age: \";\n"
                "    cin >> age;\n"
                "    cout << \"Hello, \" << name << \"! You are \" << age << \" years old.\" << endl;\n"
                "    return 0;\n}\n",
                "Generated C++ interactive name and age user-input program.",
            )
        if profile == "two_numbers" or ops_count > 0:
            out_lines = [
                "#include <iostream>",
                "using namespace std;",
                "",
                "int main() {",
                "    double a = 0, b = 0;",
                "    cout << \"Enter first number: \";",
                "    cin >> a;",
                "    cout << \"Enter second number: \";",
                "    cin >> b;",
            ]
            if ops_count == 1 and has_add:
                out_lines.append("    cout << \"Sum: \" << (a + b) << endl;")
            elif ops_count == 1 and has_sub:
                out_lines.append("    cout << \"Difference: \" << (a - b) << endl;")
            elif ops_count == 1 and has_mul:
                out_lines.append("    cout << \"Product: \" << (a * b) << endl;")
            elif ops_count == 1 and has_div:
                out_lines.append("    if (b != 0) cout << \"Quotient: \" << (a / b) << endl; else cout << \"Division by zero\" << endl;")
            else:
                out_lines.append("    cout << \"Sum: \" << (a + b) << endl;")
            out_lines.append("    return 0;")
            out_lines.append("}")
            return "\n".join(out_lines) + "\n", "Generated C++ interactive two-number user-input program."
        return (
            "#include <iostream>\n#include <string>\nusing namespace std;\n\n"
            "int main() {\n"
            "    string value;\n"
            "    cout << \"Enter your input: \";\n"
            "    getline(cin >> ws, value);\n"
            "    cout << \"You entered: \" << value << endl;\n"
            "    return 0;\n}\n",
            "Generated C++ interactive user-input program.",
        )

    if language == "c":
        if profile == "two_numbers" or ops_count > 0:
            res_expr = "a - b" if (ops_count == 1 and has_sub) else "a * b" if (ops_count == 1 and has_mul) else "a + b"
            label = "Difference" if (ops_count == 1 and has_sub) else "Product" if (ops_count == 1 and has_mul) else "Sum"
            return (
                "#include <stdio.h>\n\nint main(void) {\n"
                "    double a = 0, b = 0;\n"
                "    printf(\"Enter first number: \");\n"
                "    if (scanf(\"%lf\", &a) != 1) return 1;\n"
                "    printf(\"Enter second number: \");\n"
                "    if (scanf(\"%lf\", &b) != 1) return 1;\n"
                f"    printf(\"{label}: %.2f\\n\", {res_expr});\n"
                "    return 0;\n}\n",
                "Generated C interactive two-number scanf user-input program.",
            )
        return (
            "#include <stdio.h>\n#include <string.h>\n\nint main(void) {\n"
            "    char text[128] = \"\";\n"
            "    printf(\"Enter your input: \");\n"
            "    if (fgets(text, sizeof(text), stdin)) {\n"
            "        text[strcspn(text, \"\\r\\n\")] = '\\0';\n"
            "    }\n"
            "    printf(\"You entered: %s\\n\", text);\n"
            "    return 0;\n}\n",
            "Generated C interactive user-input program.",
        )

    if language == "java":
        if profile == "two_numbers" or ops_count > 0:
            return (
                "import java.util.Scanner;\n\npublic class Main {\n"
                "    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        System.out.print(\"Enter first number: \");\n"
                "        double a = sc.nextDouble();\n"
                "        System.out.print(\"Enter second number: \");\n"
                "        double b = sc.nextDouble();\n"
                "        System.out.println(\"Sum: \" + (a + b));\n"
                "        sc.close();\n"
                "    }\n}\n",
                "Generated Java Scanner user-input program.",
            )
        return (
            "import java.util.Scanner;\n\npublic class Main {\n"
            "    public static void main(String[] args) {\n"
            "        Scanner sc = new Scanner(System.in);\n"
            "        System.out.print(\"Enter your input: \");\n"
            "        String value = sc.nextLine();\n"
            "        System.out.println(\"You entered: \" + value);\n"
            "        sc.close();\n"
            "    }\n}\n",
            "Generated Java Scanner user-input program.",
        )

    if language in {"javascript", "typescript"}:
        ts_header = (
            "declare const require: any;\ndeclare const process: any;\nconst readline = require('readline');\n"
            if language == "typescript"
            else "const readline = require('readline');\n"
        )
        arg_type = ": string" if language == "typescript" else ""
        promise_ty = "<string>" if language == "typescript" else ""
        if profile == "two_numbers" or has_add or has_sub or has_mul or has_div:
            return (
                f"{ts_header}\n"
                "const rl = readline.createInterface({ input: process.stdin, output: process.stdout });\n"
                f"const ask = (q{arg_type}) => new Promise{promise_ty}((res) => rl.question(q, res));\n\n"
                "(async () => {\n"
                "  const a = Number(await ask('Enter first number: '));\n"
                "  const b = Number(await ask('Enter second number: '));\n"
                "  console.log('Sum:', a + b);\n"
                "  console.log('Difference:', a - b);\n"
                "  console.log('Product:', a * b);\n"
                "  if (b !== 0) console.log('Quotient:', (a / b).toFixed(4));\n"
                "  rl.close();\n"
                "})();\n",
                f"Generated interactive {language.title()} readline user-input program.",
            )
        return (
            f"{ts_header}\n"
            "const rl = readline.createInterface({ input: process.stdin, output: process.stdout });\n"
            f"const ask = (q{arg_type}) => new Promise{promise_ty}((res) => rl.question(q, res));\n\n"
            "(async () => {\n"
            "  const name = await ask('Enter your name: ');\n"
            "  const age = Number(await ask('Enter your age: '));\n"
            "  console.log(`Hello, ${String(name).trim()}! You are ${age} years old.`);\n"
            "  rl.close();\n"
            "})();\n",
            f"Generated interactive {language.title()} readline user-input program.",
        )

    if language == "go":
        if profile == "two_numbers" or has_add or has_sub or has_mul or has_div:
            return (
                "package main\n\nimport \"fmt\"\n\nfunc main() {\n"
                "\tvar a, b float64\n"
                "\tfmt.Print(\"Enter first number: \")\n"
                "\tfmt.Scan(&a)\n"
                "\tfmt.Print(\"Enter second number: \")\n"
                "\tfmt.Scan(&b)\n"
                "\tfmt.Printf(\"Sum: %.2f\\nDifference: %.2f\\nProduct: %.2f\\n\", a+b, a-b, a*b)\n"
                "\tif b != 0 {\n\t\tfmt.Printf(\"Quotient: %.2f\\n\", a/b)\n\t}\n"
                "}\n",
                "Generated Go interactive two-number user-input program.",
            )
        return (
            "package main\n\nimport (\n\t\"bufio\"\n\t\"fmt\"\n\t\"os\"\n\t\"strings\"\n)\n\n"
            "func main() {\n"
            "\treader := bufio.NewReader(os.Stdin)\n"
            "\tfmt.Print(\"Enter your name: \")\n"
            "\tname, _ := reader.ReadString('\\n')\n"
            "\tname = strings.TrimSpace(name)\n"
            "\tvar age int\n"
            "\tfmt.Print(\"Enter your age: \")\n"
            "\tfmt.Scan(&age)\n"
            "\tfmt.Printf(\"Hello %s! You are %d years old.\\n\", name, age)\n"
            "}\n",
            "Generated Go interactive user-input program.",
        )

    if language == "rust":
        return (
            "use std::io::{self, Write};\n\n"
            "fn read_input(prompt: &str) -> String {\n"
            "    print!(\"{}\", prompt);\n"
            "    let _ = io::stdout().flush();\n"
            "    let mut buf = String::new();\n"
            "    let _ = io::stdin().read_line(&mut buf);\n"
            "    buf.trim().to_string()\n"
            "}\n\n"
            "fn main() {\n"
            "    let name = read_input(\"Enter your name: \");\n"
            "    let age: i32 = read_input(\"Enter your age: \").parse().unwrap_or(0);\n"
            "    println!(\"Hello, {}! You are {} years old.\", name, age);\n"
            "}\n",
            "Generated Rust interactive user-input program.",
        )

    if language == "ruby":
        return (
            "print 'Enter your name: '\n"
            "name = (gets || '').strip\n"
            "print 'Enter your age: '\n"
            "age = (gets || '0').to_i\n"
            "puts \"Hello, #{name}! You are #{age} years old.\"\n",
            "Generated Ruby interactive user-input program.",
        )

    if language == "php":
        return (
            "<?php\n"
            "echo \"Enter your name: \";\n"
            "$name = trim(fgets(STDIN) ?: '');\n"
            "echo \"Enter your age: \";\n"
            "$age = (int) trim(fgets(STDIN) ?: '0');\n"
            "echo \"Hello, {$name}! You are {$age} years old.\" . PHP_EOL;\n",
            "Generated PHP CLI interactive user-input program.",
        )

    return (
        "#!/usr/bin/env bash\n"
        "read -r -p \"Enter your name: \" user_name\n"
        "read -r -p \"Enter your age: \" user_age\n"
        "echo \"Hello, ${user_name}! You are ${user_age} years old.\"\n",
        "Generated Bash interactive user-input script.",
    )


def build_python_algo_or_app(
    lower: str,
    prompt: str,
    wants_input: bool,
) -> Optional[tuple[str, str]]:
    """Rich Python semantic synthesizer covering algorithms, DS, OOP, utilities & games."""
    n = extract_number(prompt, 10)

    if "calculator" in lower:
        if wants_input:
            return (
                "a = float(input('Enter first number: '))\n"
                "op = input('Enter operator (+, -, *, /, %, **): ').strip()\n"
                "b = float(input('Enter second number: '))\n\n"
                "if op == '+':\n    res = a + b\n"
                "elif op == '-':\n    res = a - b\n"
                "elif op == '*':\n    res = a * b\n"
                "elif op == '/':\n    res = a / b if b != 0 else 'Undefined (division by zero)'\n"
                "elif op == '%':\n    res = a % b if b != 0 else 'Undefined (modulo by zero)'\n"
                "elif op == '**':\n    res = a ** b\n"
                "else:\n    res = f'Unsupported operator: {op}'\n\n"
                "print(f'Result: {a:g} {op} {b:g} = {res}')\n",
                "Generated interactive Python calculator with user input.",
            )
        return (
            "def calculate(a: float, op: str, b: float) -> float | str:\n"
            "    if op == '+':\n        return a + b\n"
            "    if op == '-':\n        return a - b\n"
            "    if op == '*':\n        return a * b\n"
            "    if op == '/':\n        return a / b if b != 0 else 'Division by zero error'\n"
            "    return f'Unsupported operator: {op}'\n\n"
            "print('12 + 8 =', calculate(12, '+', 8))\n"
            "print('12 - 5 =', calculate(12, '-', 5))\n"
            "print('12 * 4 =', calculate(12, '*', 4))\n"
            "print('12 / 3 =', calculate(12, '/', 3))\n",
            "Generated Python calculator program.",
        )

    if "fibonacci" in lower:
        count = min(n, 45)
        fn_block = (
            "def fibonacci_series(count: int) -> list[int]:\n"
            "    seq: list[int] = []\n"
            "    a, b = 0, 1\n"
            "    for _ in range(max(0, count)):\n"
            "        seq.append(a)\n"
            "        a, b = b, a + b\n"
            "    return seq\n\n"
        )
        if wants_input:
            return (
                fn_block
                + "n = int(input('Enter number of Fibonacci terms: '))\n"
                + "print('Fibonacci sequence:', fibonacci_series(n))\n",
                "Generated Python Fibonacci sequence program with user input.",
            )
        return (
            f"def fibonacci_series(count: int = {count}) -> list[int]:\n"
            "    seq: list[int] = []\n"
            "    a, b = 0, 1\n"
            "    for _ in range(count):\n"
            "        seq.append(a)\n"
            "        a, b = b, a + b\n"
            "    return seq\n\n"
            f"print('Fibonacci sequence:', fibonacci_series({count}))\n",
            f"Generated Python Fibonacci generator for {count} terms.",
        )

    if "prime" in lower:
        fn_block = (
            "def is_prime(num: int) -> bool:\n"
            "    if num < 2:\n"
            "        return False\n"
            "    for d in range(2, int(num ** 0.5) + 1):\n"
            "        if num % d == 0:\n"
            "            return False\n"
            "    return True\n\n"
        )
        if wants_input:
            if any(k in lower for k in ("upto", "up to", "range", "between", "list", "all")):
                return (
                    fn_block
                    + "limit = int(input('Enter upper limit for primes: '))\n"
                    + "primes = [x for x in range(2, limit + 1) if is_prime(x)]\n"
                    + "print(f'Primes up to {limit}:', primes)\n",
                    "Generated Python prime generator with user input.",
                )
            return (
                fn_block
                + "num = int(input('Enter a number to check primality: '))\n"
                + "print(f'{num} is {\"a prime\" if is_prime(num) else \"not a prime\"} number.')\n",
                "Generated Python prime checker with user input.",
            )
        limit = max(n, 20)
        return (
            fn_block
            + f"primes = [x for x in range(2, {limit} + 1) if is_prime(x)]\n"
            + f"print(f'Primes up to {limit}:', primes)\n",
            f"Generated Python prime number finder up to {limit}.",
        )

    if "factorial" in lower:
        fn_block = (
            "def factorial(n: int) -> int:\n"
            "    if n < 0:\n"
            "        raise ValueError('Factorial is undefined for negative numbers.')\n"
            "    result = 1\n"
            "    for i in range(2, n + 1):\n"
            "        result *= i\n"
            "    return result\n\n"
        )
        if wants_input:
            return (
                fn_block
                + "num = int(input('Enter a non-negative integer: '))\n"
                + "print(f'Factorial of {num} =', factorial(num))\n",
                "Generated Python factorial program with user input.",
            )
        num = min(n, 20)
        return (
            fn_block + f"print(f'Factorial of {num} =', factorial({num}))\n",
            f"Generated Python factorial calculator for {num}.",
        )

    if "palindrome" in lower:
        fn_block = (
            "def is_palindrome(text: str) -> bool:\n"
            "    cleaned = ''.join(ch.lower() for ch in text if ch.isalnum())\n"
            "    return cleaned == cleaned[::-1]\n\n"
        )
        if wants_input:
            return (
                fn_block
                + "word = input('Enter a word or phrase: ')\n"
                + "print(f'{word!r} is', 'a palindrome.' if is_palindrome(word) else 'not a palindrome.')\n",
                "Generated Python palindrome checker with user input.",
            )
        return (
            fn_block
            + "for word in ['racecar', 'Ray Compiler', 'madam', 'level']:\n"
            + "    print(f'{word!r} -> {is_palindrome(word)}')\n",
            "Generated Python palindrome checker.",
        )

    if any(k in lower for k in ("even or odd", "odd or even", "even odd")):
        if wants_input or True:
            expr = "int(input('Enter an integer: '))" if wants_input else str(extract_number(prompt, 42))
            return (
                f"num = {expr}\n"
                "if num % 2 == 0:\n"
                "    print(f'{num} is Even')\n"
                "else:\n"
                "    print(f'{num} is Odd')\n",
                "Generated Python Even or Odd checker program.",
            )

    if "armstrong" in lower:
        val_expr = "int(input('Enter a positive integer: '))" if wants_input else str(extract_number(prompt, 153))
        return (
            "def is_armstrong(num: int) -> bool:\n"
            "    digits = [int(d) for d in str(abs(num))]\n"
            "    power = len(digits)\n"
            "    return sum(d ** power for d in digits) == num\n\n"
            f"n = {val_expr}\n"
            "print(f'{n} is', 'an Armstrong number.' if is_armstrong(n) else 'not an Armstrong number.')\n",
            "Generated Python Armstrong number checker.",
        )

    if "leap year" in lower:
        val_expr = "int(input('Enter a year (e.g. 2024): '))" if wants_input else str(extract_number(prompt, 2024))
        return (
            "def is_leap_year(year: int) -> bool:\n"
            "    return (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)\n\n"
            f"year = {val_expr}\n"
            "print(f'{year} is', 'a Leap Year.' if is_leap_year(year) else 'not a Leap Year.')\n",
            "Generated Python leap year checker.",
        )

    if any(k in lower for k in ("gcd", "hcf", "lcm")):
        a_expr = "int(input('Enter first integer: '))" if wants_input else "24"
        b_expr = "int(input('Enter second integer: '))" if wants_input else "36"
        return (
            "import math\n\n"
            f"a = {a_expr}\n"
            f"b = {b_expr}\n"
            "gcd_val = math.gcd(a, b)\n"
            "lcm_val = abs(a * b) // gcd_val if gcd_val else 0\n"
            "print(f'GCD/HCF of {a} and {b} = {gcd_val}')\n"
            "print(f'LCM of {a} and {b} = {lcm_val}')\n",
            "Generated Python GCD/HCF & LCM calculator.",
        )

    if any(k in lower for k in ("temperature", "celsius", "fahrenheit", "kelvin")):
        if "fahrenheit" in lower and "to celsius" in lower:
            f_expr = "float(input('Enter temperature in Fahrenheit: '))" if wants_input else "77.0"
            return (
                f"fahrenheit = {f_expr}\n"
                "celsius = (fahrenheit - 32) * 5 / 9\n"
                "print(f'{fahrenheit:.2f} F = {celsius:.2f} C')\n",
                "Generated Fahrenheit to Celsius converter.",
            )
        c_expr = "float(input('Enter temperature in Celsius: '))" if wants_input else "25.0"
        if "fahrenheit" in lower and "kelvin" not in lower:
            return (
                f"celsius = {c_expr}\n"
                "fahrenheit = (celsius * 9 / 5) + 32\n"
                "print(f'{celsius:.2f} C = {fahrenheit:.2f} F')\n",
                "Generated Celsius to Fahrenheit converter.",
            )
        return (
            f"celsius = {c_expr}\n"
            "fahrenheit = (celsius * 9 / 5) + 32\n"
            "kelvin = celsius + 273.15\n"
            "print(f'{celsius:.2f} C = {fahrenheit:.2f} F = {kelvin:.2f} K')\n",
            "Generated Python temperature converter.",
        )

    if any(k in lower for k in ("area", "perimeter", "circumference")):
        if "circle" in lower:
            r_expr = "float(input('Enter radius: '))" if wants_input else "5.0"
            return (
                "import math\n\n"
                f"r = {r_expr}\n"
                "area = math.pi * r * r\n"
                "print(f'Area of circle: {area:.2f}')\n",
                "Generated circle area calculator.",
            )
        l_expr = "float(input('Enter length: '))" if wants_input else "8.0"
        w_expr = "float(input('Enter width: '))" if wants_input else "5.0"
        return (
            f"length = {l_expr}\n"
            f"width = {w_expr}\n"
            "print(f'Area: {length * width:.2f}')\n",
            "Generated rectangle area calculator.",
        )

    if any(k in lower for k in ("positive", "negative")):
        num_expr = "float(input('Enter a number: '))" if wants_input else "-5"
        return (
            f"num = {num_expr}\n"
            "if num > 0:\n    print('Positive')\n"
            "elif num < 0:\n    print('Negative')\n"
            "else:\n    print('Zero')\n",
            "Generated Positive/Negative/Zero checker.",
        )

    if "voting" in lower or "eligible" in lower:
        age_expr = "int(input('Enter your age: '))" if wants_input else "20"
        return (
            f"age = {age_expr}\n"
            "print('Eligible to vote' if age >= 18 else 'Not eligible to vote')\n",
            "Generated voting eligibility checker.",
        )

    if "fizzbuzz" in lower:
        limit = extract_number(prompt, 15)
        n_expr = "int(input('Enter limit N: '))" if wants_input else str(limit)
        return (
            f"n = {n_expr}\n"
            "for i in range(1, n + 1):\n"
            "    if i % 15 == 0: print('FizzBuzz')\n"
            "    elif i % 3 == 0: print('Fizz')\n"
            "    elif i % 5 == 0: print('Buzz')\n"
            "    else: print(i)\n",
            "Generated Python FizzBuzz program.",
        )

    if "reverse" in lower and ("number" in lower or "digit" in lower or "integer" in lower):
        num_expr = "int(input('Enter an integer: '))" if wants_input else "12345"
        return (
            f"num = {num_expr}\n"
            "sign = -1 if num < 0 else 1\n"
            "rev = sign * int(str(abs(num))[::-1])\n"
            "print('Reversed:', rev)\n",
            "Generated Python number reversal program.",
        )

    if "sum of digit" in lower or "digit sum" in lower:
        num_expr = "int(input('Enter an integer: '))" if wants_input else "4829"
        return (
            f"num = abs({num_expr})\n"
            "digit_sum = sum(int(d) for d in str(num))\n"
            "print('Sum of digits:', digit_sum)\n",
            "Generated Python sum-of-digits program.",
        )

    if "decimal" in lower and "binary" in lower:
        num_expr = "int(input('Enter integer: '))" if wants_input else "42"
        return (
            f"num = {num_expr}\n"
            "print(f'Binary of {num}: {bin(num)[2:]}')\n",
            "Generated decimal to binary converter.",
        )

    if "bmi" in lower:
        w_expr = "float(input('Enter weight in kg: '))" if wants_input else "70.0"
        h_expr = "float(input('Enter height in meters (e.g. 1.75): '))" if wants_input else "1.75"
        return (
            f"weight = {w_expr}\n"
            f"height = {h_expr}\n"
            "bmi = weight / (height ** 2)\n"
            "category = 'Underweight' if bmi < 18.5 else 'Normal' if bmi < 25 else 'Overweight' if bmi < 30 else 'Obese'\n"
            "print(f'BMI: {bmi:.2f} ({category})')\n",
            "Generated Python BMI calculator.",
        )

    if any(k in lower for k in ("simple interest", "compound interest", "interest")):
        p_expr = "float(input('Enter principal amount: '))" if wants_input else "10000.0"
        r_expr = "float(input('Enter annual rate (%): '))" if wants_input else "7.5"
        t_expr = "float(input('Enter time (years): '))" if wants_input else "3.0"
        if "compound" in lower and "simple" not in lower:
            return (
                f"principal = {p_expr}\n"
                f"rate = {r_expr}\n"
                f"years = {t_expr}\n"
                "amount = principal * ((1 + rate / 100) ** years)\n"
                "ci = amount - principal\n"
                "print(f'Compound Interest: {ci:.2f} (Total: {amount:.2f})')\n",
                "Generated Python Compound Interest calculator.",
            )
        return (
            f"principal = {p_expr}\n"
            f"rate = {r_expr}\n"
            f"years = {t_expr}\n"
            "si = (principal * rate * years) / 100\n"
            "print(f'Simple Interest: {si:.2f} (Total: {principal + si:.2f})')\n",
            "Generated Python Simple Interest calculator.",
        )

    if "swap" in lower:
        a_expr = "input('Enter first value (a): ')" if wants_input else "10"
        b_expr = "input('Enter second value (b): ')" if wants_input else "25"
        return (
            f"a = {a_expr}\n"
            f"b = {b_expr}\n"
            "print('Before swap: a =', a, '| b =', b)\n"
            "a, b = b, a\n"
            "print('After swap:  a =', a, '| b =', b)\n",
            "Generated Python variable swap program.",
        )

    if (
        any(k in lower for k in ("reverse string", "reverse a string", "vowel", "anagram", "word count", "word frequency"))
        or ("word" in lower and any(k in lower for k in ("count", "frequency", "occurrence")))
        or (("character" in lower or "char" in lower) and "frequency" in lower)
    ):
        text_expr = "input('Enter text: ')" if wants_input else "'Ray Compiler builds fast code and clean output fast'"
        if "anagram" in lower:
            s1 = "input('Enter first word: ')" if wants_input else "'listen'"
            s2 = "input('Enter second word: ')" if wants_input else "'silent'"
            return (
                "def are_anagrams(s1: str, s2: str) -> bool:\n"
                "    clean = lambda s: sorted(ch.lower() for ch in s if ch.isalnum())\n"
                "    return clean(s1) == clean(s2)\n\n"
                f"w1, w2 = {s1}, {s2}\n"
                "print(f'{w1!r} & {w2!r} ->', 'Anagrams' if are_anagrams(w1, w2) else 'Not anagrams')\n",
                "Generated Python anagram checker.",
            )
        if ("character" in lower or "char" in lower) and "frequency" in lower:
            return (
                "from collections import Counter\n\n"
                f"text = {text_expr}\n"
                "freq = Counter(ch for ch in text if not ch.isspace())\n"
                "print('Character Frequencies:', dict(freq))\n",
                "Generated Python character frequency counter.",
            )
        if "word count" in lower or "frequency" in lower or ("word" in lower and any(k in lower for k in ("count", "occurrence"))):
            return (
                "from collections import Counter\n\n"
                f"text = {text_expr}\n"
                "words = [w.strip('.,!?;:') .lower() for w in text.split() if w.strip('.,!?;:')]\n"
                "freq = Counter(words)\n"
                "print('Total Words:', len(words))\n"
                "for word, cnt in freq.items():\n"
                "    print(f'{word}: {cnt}')\n",
                "Generated Python word frequency counter.",
            )
        if "vowel" in lower:
            return (
                f"text = {text_expr}\n"
                "vowels = sum(1 for ch in text.lower() if ch in 'aeiou')\n"
                "print('Vowels:', vowels)\n",
                "Generated Python vowel counter.",
            )
        return (
            f"text = {text_expr}\n"
            "print('Reversed:', text[::-1])\n",
            "Generated Python string reversal program.",
        )

    if any(k in lower for k in ("table", "multiplication")) and "matrix" not in lower:
        num = extract_number(prompt, 7)
        num_expr = "int(input('Enter number for multiplication table: '))" if wants_input else str(num)
        return (
            f"num = {num_expr}\n"
            "for i in range(1, 11):\n"
            "    print(f'{num} x {i} = {num * i}')\n",
            "Generated Python multiplication table script.",
        )

    if any(k in lower for k in ("pyramid", "triangle", "diamond", "star pattern", "pattern printing")) or (
        re.search(r"\bpattern\b", lower) and not any(k in lower for k in ("pattern match", "kmp", "rabin", "regex", "subsequence"))
    ):
        rows = min(extract_number(prompt, 5), 15)
        r_expr = "int(input('Enter number of rows: '))" if wants_input else str(rows)
        if any(k in lower for k in ("alphabet", "letter", "character")) or re.search(r"\ba\s+b\s+c\b", lower):
            return (
                f"rows = {r_expr}\n"
                "for i in range(1, rows + 1):\n"
                "    row = ' '.join(chr(64 + j) for j in range(1, i + 1))\n"
                "    print(row)\n",
                "Generated Python alphabet pattern program.",
            )
        if any(k in lower for k in ("number", "digit", "numeric")) or "1 2" in lower:
            if "pyramid" in lower:
                return (
                    f"rows = {r_expr}\n"
                    "for i in range(1, rows + 1):\n"
                    "    pad = ' ' * (rows - i)\n"
                    "    nums = ' '.join(str(j) for j in range(1, i + 1))\n"
                    "    print(pad + nums)\n",
                    "Generated Python number pyramid pattern program.",
                )
            return (
                f"rows = {r_expr}\n"
                "for i in range(1, rows + 1):\n"
                "    print(' '.join(str(j) for j in range(1, i + 1)))\n",
                "Generated Python number pattern program.",
            )
        if "diamond" in lower:
            return (
                f"rows = {r_expr}\n"
                "for i in range(1, rows + 1):\n"
                "    print(' ' * (rows - i) + '*' * (2 * i - 1))\n"
                "for i in range(rows - 1, 0, -1):\n"
                "    print(' ' * (rows - i) + '*' * (2 * i - 1))\n",
                "Generated Python diamond star pattern program.",
            )
        return (
            f"rows = {r_expr}\n"
            "for i in range(1, rows + 1):\n"
            "    print(' ' * (rows - i) + '*' * (2 * i - 1))\n",
            "Generated Python star pyramid pattern program.",
        )

    if (
        any(k in lower for k in ("binary search", "linear search", "bubble sort", "merge sort", "quick sort", "two sum"))
        or (re.search(r"\bsort\b", lower) and not any(k in lower for k in ("topological", "counting", "radix", "heap", "bucket", "shell")))
    ):
        if "binary search" in lower:
            t_expr = "int(input('Enter target value to search: '))" if wants_input else "24"
            return (
                "def binary_search(arr: list[int], target: int) -> int:\n"
                "    low, high = 0, len(arr) - 1\n"
                "    while low <= high:\n"
                "        mid = (low + high) // 2\n"
                "        if arr[mid] == target:\n"
                "            return mid\n"
                "        if arr[mid] < target:\n"
                "            low = mid + 1\n"
                "        else:\n"
                "            high = mid - 1\n"
                "    return -1\n\n"
                "nums = [3, 7, 12, 19, 24, 31, 45]\n"
                f"target = {t_expr}\n"
                "idx = binary_search(nums, target)\n"
                "print('Array:', nums)\n"
                "print(f'Target {target} index:', idx)\n",
                "Generated Python binary search implementation.",
            )
        if "two sum" in lower:
            return (
                "def two_sum(nums: list[int], target: int) -> tuple[int, int] | None:\n"
                "    seen: dict[int, int] = {}\n"
                "    for idx, val in enumerate(nums):\n"
                "        need = target - val\n"
                "        if need in seen:\n"
                "            return (seen[need], idx)\n"
                "        seen[val] = idx\n"
                "    return None\n\n"
                "arr = [2, 7, 11, 15]\n"
                "print('Indices for target 9:', two_sum(arr, 9))\n",
                "Generated O(n) Python Two Sum solution.",
            )
        if wants_input:
            desc = ", reverse=True" if any(k in lower for k in ("desc", "reverse")) else ""
            return (
                "raw = input('Enter integers separated by spaces: ').strip()\n"
                "data = [int(x) for x in raw.replace(',', ' ').split()]\n"
                "print('Original:', data)\n"
                f"print('Sorted:  ', sorted(data{desc}))\n",
                "Generated Python sorting program with user input.",
            )
        return (
            "def quick_sort(arr: list[int]) -> list[int]:\n"
            "    if len(arr) <= 1:\n"
            "        return arr\n"
            "    pivot = arr[len(arr) // 2]\n"
            "    left = [x for x in arr if x < pivot]\n"
            "    mid = [x for x in arr if x == pivot]\n"
            "    right = [x for x in arr if x > pivot]\n"
            "    return quick_sort(left) + mid + quick_sort(right)\n\n"
            "data = [38, 27, 43, 3, 9, 82, 10]\n"
            "print('Original:', data)\n"
            "print('Sorted:  ', quick_sort(data))\n",
            "Generated Python Quick Sort implementation.",
        )

    if any(k in lower for k in ("stack", "queue", "linked list", "bfs", "dfs", "parentheses")):
        if "linked list" in lower:
            return (
                "class Node:\n"
                "    def __init__(self, data: int, nxt=None) -> None:\n"
                "        self.data = data\n"
                "        self.next = nxt\n\n"
                "class LinkedList:\n"
                "    def __init__(self) -> None:\n"
                "        self.head = None\n\n"
                "    def append(self, value: int) -> None:\n"
                "        if not self.head:\n"
                "            self.head = Node(value)\n"
                "            return\n"
                "        cur = self.head\n"
                "        while cur.next:\n"
                "            cur = cur.next\n"
                "        cur.next = Node(value)\n\n"
                "    def to_list(self) -> list[int]:\n"
                "        out, cur = [], self.head\n"
                "        while cur:\n"
                "            out.append(cur.data)\n"
                "            cur = cur.next\n"
                "        return out\n\n"
                "ll = LinkedList()\n"
                "for val in [10, 20, 30, 40]:\n"
                "    ll.append(val)\n"
                "print('Linked List:', ' -> '.join(map(str, ll.to_list())))\n",
                "Generated Python Singly Linked List implementation.",
            )
        if "bfs" in lower or "dfs" in lower:
            return (
                "from collections import deque\n\n"
                "graph = {'A': ['B', 'C'], 'B': ['D', 'E'], 'C': ['F'], 'D': [], 'E': ['F'], 'F': []}\n\n"
                "def bfs(start: str) -> list[str]:\n"
                "    visited, order, q = {start}, [], deque([start])\n"
                "    while q:\n"
                "        node = q.popleft()\n"
                "        order.append(node)\n"
                "        for nxt in graph[node]:\n"
                "            if nxt not in visited:\n"
                "                visited.add(nxt)\n"
                "                q.append(nxt)\n"
                "    return order\n\n"
                "print('BFS traversal from A:', bfs('A'))\n",
                "Generated Python BFS graph traversal.",
            )
        if "queue" in lower:
            if "stack" in lower:
                return (
                    "class QueueUsingStacks:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._in: list[int] = []\n"
                    "        self._out: list[int] = []\n\n"
                    "    def enqueue(self, value: int) -> None:\n"
                    "        self._in.append(value)\n\n"
                    "    def dequeue(self) -> int:\n"
                    "        if not self._out:\n"
                    "            while self._in:\n"
                    "                self._out.append(self._in.pop())\n"
                    "        return self._out.pop()\n\n"
                    "q = QueueUsingStacks()\n"
                    "for x in [10, 20, 30]:\n"
                    "    q.enqueue(x)\n"
                    "print('Dequeued first:', q.dequeue())\n"
                    "print('Dequeued next: ', q.dequeue())\n",
                    "Generated Python FIFO Queue implemented using two stacks.",
                )
            return (
                "from collections import deque\n\n"
                "class Queue:\n"
                "    def __init__(self) -> None:\n"
                "        self._items: deque[int] = deque()\n\n"
                "    def enqueue(self, item: int) -> None:\n"
                "        self._items.append(item)\n\n"
                "    def dequeue(self) -> int:\n"
                "        return self._items.popleft()\n\n"
                "    def peek(self) -> int:\n"
                "        return self._items[0]\n\n"
                "q = Queue()\n"
                "for x in [10, 20, 30]:\n"
                "    q.enqueue(x)\n"
                "print('Front element:', q.peek())\n"
                "print('Dequeued:', q.dequeue())\n",
                "Generated Python FIFO Queue data structure.",
            )
        return (
            "class Stack:\n"
            "    def __init__(self) -> None:\n"
            "        self._items: list[int] = []\n\n"
            "    def push(self, item: int) -> None:\n"
            "        self._items.append(item)\n\n"
            "    def pop(self) -> int:\n"
            "        return self._items.pop()\n\n"
            "    def peek(self) -> int:\n"
            "        return self._items[-1]\n\n"
            "s = Stack()\n"
            "for x in [10, 20, 30]:\n    s.push(x)\n"
            "print('Top element:', s.peek())\n"
            "print('Popped:', s.pop())\n",
            "Generated Python Stack data structure.",
        )

    if any(k in lower for k in ("matrix", "transpose")):
        return (
            "A = [[1, 2, 3], [4, 5, 6]]\n"
            "B = [[7, 8], [9, 10], [11, 12]]\n"
            "transpose_a = [[row[i] for row in A] for i in range(len(A[0]))]\n"
            "product = [[sum(A[i][k] * B[k][j] for k in range(len(B))) for j in range(len(B[0]))] for i in range(len(A))]\n"
            "print('Transpose of A:', transpose_a)\n"
            "print('A x B:', product)\n",
            "Generated Python matrix transpose and multiplication script.",
        )

    if any(k in lower for k in ("weather", "forecast", "temperature app")):
        city_expr = "input('Enter city (Tokyo, London, Mumbai, New York): ').strip()" if wants_input else "'Tokyo'"
        return (
            "WEATHER_DATA = {\n"
            "    'tokyo': {'temp_c': 21, 'humidity': 58, 'condition': 'Clear Skies'},\n"
            "    'london': {'temp_c': 14, 'humidity': 74, 'condition': 'Partly Cloudy'},\n"
            "    'mumbai': {'temp_c': 31, 'humidity': 78, 'condition': 'Humid & Sunny'},\n"
            "    'new york': {'temp_c': 18, 'humidity': 61, 'condition': 'Breezy'},\n"
            "}\n\n"
            "def show_weather(city: str) -> None:\n"
            "    info = WEATHER_DATA.get(city.lower())\n"
            "    if not info:\n"
            "        print(f'City {city!r} not in sample forecast. Available:', ', '.join(k.title() for k in WEATHER_DATA))\n"
            "        return\n"
            "    print(f\"{city.title()}: {info['temp_c']} C | Humidity {info['humidity']}% | {info['condition']}\")\n\n"
            f"city = {city_expr}\n"
            "show_weather(city)\n",
            "Generated Python weather forecast lookup program.",
        )

    if any(k in lower for k in ("simple game", "mini game", "text game", "guess", "rock paper", "dice", "quiz", "password gen", "todo")):
        if "password gen" in lower or ("password" in lower and "generat" in lower):
            length = extract_number(prompt, 14)
            return (
                "import secrets\nimport string\n\n"
                "def generate_password(length: int = 14) -> str:\n"
                "    chars = string.ascii_letters + string.digits + '!@#$%^&*'\n"
                "    return ''.join(secrets.choice(chars) for _ in range(length))\n\n"
                f"print('Generated Password:', generate_password({length}))\n",
                "Generated cryptographically strong Python password generator.",
            )
        if "guess" in lower or "simple game" in lower or "mini game" in lower or "text game" in lower:
            guess_expr = "int(input('Guess a number between 1 and 10: '))" if wants_input else "random.randint(1, 10)"
            return (
                "import random\n\n"
                "secret = random.randint(1, 10)\n"
                f"guess = {guess_expr}\n"
                "if guess == secret:\n"
                "    print(f'Spot on! You guessed {secret} correctly!')\n"
                "elif guess < secret:\n"
                "    print(f'Too low ({guess}); secret number was {secret}.')\n"
                "else:\n"
                "    print(f'Too high ({guess}); secret number was {secret}.')\n",
                "Generated Python number guessing game.",
            )
        if "rock" in lower and "paper" in lower:
            user_expr = "input('Choose rock, paper, or scissors: ').strip().lower()" if wants_input else "'rock'"
            return (
                "import random\n\n"
                "choices = ['rock', 'paper', 'scissors']\n"
                f"player = {user_expr}\n"
                "cpu = random.choice(choices)\n"
                "print(f'You: {player} | Computer: {cpu}')\n"
                "if player == cpu:\n    print('Result: Tie!')\n"
                "elif (player, cpu) in {('rock', 'scissors'), ('paper', 'rock'), ('scissors', 'paper')}:\n"
                "    print('Result: You Win!')\n"
                "else:\n    print('Result: Computer Wins!')\n",
                "Generated Python Rock-Paper-Scissors game.",
            )

    if any(k in lower for k in ("regex", "email valid", "json", "file", "async")):
        if "json" in lower:
            return (
                "import json\n\n"
                "record = {'project': 'Ray Compiler', 'languages': ['Python', 'C++', 'Rust'], 'fast': True}\n"
                "encoded = json.dumps(record, indent=2)\n"
                "decoded = json.loads(encoded)\n"
                "print('Serialized JSON:\\n' + encoded)\n"
                "print('Decoded Languages:', decoded['languages'])\n",
                "Generated Python JSON serialization & parsing script.",
            )
        if "regex" in lower or "email" in lower:
            mail_expr = "input('Enter an email address to validate: ').strip()" if wants_input else "'dev@raycompiler.io'"
            return (
                "import re\n\n"
                "PATTERN = re.compile(r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}$')\n"
                f"email = {mail_expr}\n"
                "print(email, '->', 'Valid email' if PATTERN.match(email) else 'Invalid email')\n",
                "Generated Python regex email validator.",
            )
        if "async" in lower:
            return (
                "import asyncio\n\n"
                "async def fetch_task(name: str, delay: float) -> str:\n"
                "    await asyncio.sleep(delay)\n"
                "    return f'{name} completed in {delay:.2f}s'\n\n"
                "async def main() -> None:\n"
                "    results = await asyncio.gather(\n"
                "        fetch_task('Worker-A', 0.05),\n"
                "        fetch_task('Worker-B', 0.08),\n"
                "    )\n"
                "    for r in results:\n"
                "        print(r)\n\n"
                "asyncio.run(main())\n",
                "Generated Python asyncio concurrent workflow script.",
            )

    if any(k in lower for k in ("class ", "bank", "oop", "object oriented", "student class")):
        if "bank" in lower:
            return (
                "class BankAccount:\n"
                "    def __init__(self, owner: str, balance: float = 0.0) -> None:\n"
                "        self.owner = owner\n"
                "        self.balance = balance\n\n"
                "    def deposit(self, amount: float) -> None:\n"
                "        if amount > 0:\n"
                "            self.balance += amount\n\n"
                "    def withdraw(self, amount: float) -> bool:\n"
                "        if 0 < amount <= self.balance:\n"
                "            self.balance -= amount\n"
                "            return True\n"
                "        return False\n\n"
                "acc = BankAccount('Chayan', 1000.0)\n"
                "acc.deposit(500.0)\n"
                "acc.withdraw(250.0)\n"
                "print(f'{acc.owner} Balance: {acc.balance:.2f}')\n",
                "Generated Python BankAccount OOP class example.",
            )
        return (
            "class Student:\n"
            "    def __init__(self, name: str, grade: str) -> None:\n"
            "        self.name = name\n"
            "        self.grade = grade\n\n"
            "    def describe(self) -> str:\n"
            "        return f'Student(name={self.name}, grade={self.grade})'\n\n"
            "s = Student('Ava', 'A')\n"
            "print(s.describe())\n",
            "Generated Python Student OOP class example.",
        )

    if any(k in lower for k in ("largest", "greatest", "biggest", "maximum")) and any(
        k in lower for k in ("number", "three", "3", "two", "2", "list", "array")
    ):
        if wants_input:
            return build_user_input_program("python", lower, prompt)
        return (
            "nums = [14, 42, 27]\n"
            "print('Numbers:', nums)\n"
            "print('Largest:', max(nums))\n",
            "Generated Python largest number finder.",
        )

    if any(k in lower for k in ("smallest", "minimum")) and any(
        k in lower for k in ("number", "three", "3", "two", "2", "list", "array")
    ):
        if wants_input:
            return build_user_input_program("python", lower, prompt)
        return (
            "nums = [14, 42, 27]\n"
            "print('Numbers:', nums)\n"
            "print('Smallest:', min(nums))\n",
            "Generated Python smallest number finder.",
        )

    if wants_input:
        return build_user_input_program("python", lower, prompt)

    if any(k in lower for k in ("two number", "2 number", "add two", "subtract two", "multiply two", "divide two")):
        if "subtract" in lower or "difference" in lower:
            return ("a, b = 25, 10\nprint(f'Difference: {a - b}')\n", "Generated two-number subtraction script.")
        if "multiply" in lower or "product" in lower:
            return ("a, b = 12, 5\nprint(f'Product: {a * b}')\n", "Generated two-number multiplication script.")
        if "divide" in lower or "quotient" in lower:
            return ("a, b = 20, 4\nprint(f'Quotient: {a / b:g}')\n", "Generated two-number division script.")
        return ("a, b = 15, 25\nprint(f'Sum: {a + b}')\n", "Generated two-number addition script.")

    return None


def synthesize_custom_python_with_meta(lower: str, prompt: str) -> tuple[str, str, bool]:
    """Infer structured Python programs and report whether an exact prompt match was found."""
    code, expl = synthesize_custom_python(lower, prompt)
    is_generic = expl == "Generated generic runnable Python starter solution."
    return code, ("Generated structured runnable Python solution." if is_generic else expl), not is_generic


def synthesize_custom_python(lower: str, prompt: str) -> tuple[str, str]:
    """Infer structured Python programs from numeric ranges, arithmetic, functions, or loops."""
    # Range requests: "print numbers from 1 to 20", "sum of numbers 1 to 100", "even numbers 1 to 50"
    m_range = re.search(r"\b(\d{1,4})\s*(?:to|through|-|\.\.)\s*(\d{1,4})\b", lower)
    if m_range:
        lo, hi = int(m_range.group(1)), min(int(m_range.group(2)), int(m_range.group(1)) + 500)
        if lo > hi:
            lo, hi = hi, lo
        if re.search(r"\b(sum|total|add)\b", lower):
            return (
                f"nums = list(range({lo}, {hi} + 1))\n"
                f"print(f'Sum from {lo} to {hi} =', sum(nums))\n",
                f"Generated Python sum over range {lo} to {hi}.",
            )
        if re.search(r"\beven\b", lower):
            return (
                f"evens = [x for x in range({lo}, {hi} + 1) if x % 2 == 0]\n"
                f"print(f'Even numbers ({lo}..{hi}):', evens)\n",
                f"Generated Python even-number finder from {lo} to {hi}.",
            )
        if re.search(r"\bodd\b", lower):
            return (
                f"odds = [x for x in range({lo}, {hi} + 1) if x % 2 != 0]\n"
                f"print(f'Odd numbers ({lo}..{hi}):', odds)\n",
                f"Generated Python odd-number finder from {lo} to {hi}.",
            )
        return (
            f"for x in range({lo}, {hi} + 1):\n"
            "    print(x)\n",
            f"Generated Python loop printing {lo} through {hi}.",
        )

    # Explicit function specification: "function called foo" / "def foo" / "function named foo"
    m_fn = re.search(r"\b(?:def|function\s+(?:called|named)?)\s+([a-zA-Z_][a-zA-Z0-9_]*)", prompt)
    if m_fn:
        fn_name = m_fn.group(1)
        return (
            f"def {fn_name}(value):\n"
            f"    \"\"\"Auto-structured handler for {fn_name}.\"\"\"\n"
            "    return value\n\n"
            f"sample = input('Enter input for {fn_name}: ')\n"
            f"print('Result:', {fn_name}(sample))\n",
            f"Generated Python function '{fn_name}' reading user input.",
        )

    # Direct arithmetic on two literal numbers in prompt: "add 15 and 27" / "multiply 6 by 9"
    nums = [int(x) for x in re.findall(r"\b\d{1,6}\b", prompt)]
    if len(nums) >= 2 and any(k in lower for k in ("add", "sum", "subtract", "multiply", "divide", "average")):
        a, b = nums[0], nums[1]
        if any(k in lower for k in ("multiply", "product")):
            return (f"a, b = {a}, {b}\nprint(f'{a} * {b} = {{a * b}}')\n", f"Computed product of {a} and {b}.")
        if any(k in lower for k in ("subtract", "difference")):
            return (f"a, b = {a}, {b}\nprint(f'{a} - {b} = {{a - b}}')\n", f"Computed difference of {a} and {b}.")
        if "divide" in lower or "quotient" in lower:
            return (
                f"a, b = {a}, {b}\n"
                "print(f'{a} / {b} =', a / b if b != 0 else 'undefined')\n",
                f"Computed quotient of {a} and {b}.",
            )
        if "average" in lower or "mean" in lower:
            return (f"nums = {nums[:10]}\nprint('Average:', sum(nums) / len(nums))\n", "Computed average of numbers.")
        return (f"a, b = {a}, {b}\nprint(f'{a} + {b} = {{a + b}}')\n", f"Computed sum of {a} and {b}.")

    if "hello" in lower:
        return ("print('Hello, World!')\n", "Generated Hello World Python program.")

    # Prompt-adaptive fallback (never emit unrelated numeric dummy arrays)
    clean_words = [
        w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", lower)
        if w not in {"write", "create", "build", "make", "code", "program", "script", "python", "a", "an", "the", "to", "for", "of", "in", "that", "which", "using", "with"}
    ]
    slug = "_".join(clean_words[:4])[:32] or "run_task"
    if any(k in lower for k in ("word", "string", "text", "sentence", "char", "letter")):
        return (
            f"def {slug}(text: str) -> dict[str, object]:\n"
            "    words = text.split()\n"
            "    return {'length': len(text), 'words': len(words), 'uppercase': text.upper(), 'reversed': text[::-1]}\n\n"
            "sample = 'Hello from Ray Compiler'\n"
            f"for k, v in {slug}(sample).items():\n"
            "    print(f'{k}: {v}')\n",
            "Generated generic runnable Python starter solution.",
        )

    return (
        "def run_interactive_task() -> None:\n"
        f"    \"\"\"Task runner for: {prompt.strip()[:100]}.\"\"\"\n"
        "    steps = ['Initialize', 'Process input', 'Verify output']\n"
        "    for idx, step in enumerate(steps, 1):\n"
        "        print(f'Step {idx}: {step} -> OK')\n\n\n"
        "if __name__ == '__main__':\n"
        "    run_interactive_task()\n",
        "Generated generic runnable Python starter solution.",
    )


def build_non_python_program(
    language: str,
    lower: str,
    prompt: str,
    wants_input: bool,
) -> tuple[str, str]:
    """Backwards-compatible multi-language synthesizer returning (code, explanation)."""
    code, expl, _ = build_non_python_program_with_meta(language, lower, prompt, wants_input)
    return code, expl


def build_non_python_program_with_meta(
    language: str,
    lower: str,
    prompt: str,
    wants_input: bool,
) -> tuple[str, str, bool]:
    """Multi-language synthesizer returning (code, explanation, is_specific_match)."""
    if wants_input and not any(
        k in lower for k in ("fibonacci", "prime", "factorial", "palindrome", "even", "odd", "calculator", "sort", "table")
    ):
        code, expl = build_user_input_program(language, lower, prompt)
        return code, expl, True

    n = extract_number(prompt, 10)
    is_fib = bool(re.search(r"\bfibonacci\b", lower))
    is_prime = bool(re.search(r"\bprime\b", lower))
    is_fact = bool(re.search(r"\bfactorial\b", lower))
    is_pal = bool(re.search(r"\bpalindrome\b", lower))
    is_even_odd = bool(re.search(r"\b(even|odd)\b", lower))
    is_calc = bool(re.search(r"\bcalculator\b", lower))
    is_sort = bool(re.search(r"\b(sort|sorting|array|sum|reduce)\b", lower))
    is_table = "multiplication table" in lower or bool(re.search(r"\btable\b", lower))
    clean_comment = prompt.strip().replace("\n", " ")[:100]

    def _spec(res: tuple[str, str]) -> tuple[str, str, bool]:
        return res[0], res[1], True

    if language == "cpp":
        if is_calc and wants_input:
            return _spec((
                "#include <iostream>\nusing namespace std;\n\nint main() {\n"
                "    double a, b; char op;\n"
                "    cout << \"Enter first number, operator (+ - * /), second number: \";\n"
                "    cin >> a >> op >> b;\n"
                "    if (op == '+') cout << a + b << endl;\n"
                "    else if (op == '-') cout << a - b << endl;\n"
                "    else if (op == '*') cout << a * b << endl;\n"
                "    else if (op == '/') cout << (b != 0 ? to_string(a / b) : \"Division by zero\") << endl;\n"
                "    else cout << \"Unsupported operator\" << endl;\n"
                "    return 0;\n}\n",
                "Generated interactive C++20 calculator.",
            ))
        if is_even_odd:
            if wants_input:
                return _spec((
                    "#include <iostream>\nusing namespace std;\n\nint main() {\n"
                    "    long long num = 0;\n    cout << \"Enter an integer: \";\n    cin >> num;\n"
                    "    cout << num << (num % 2 == 0 ? \" is Even\" : \" is Odd\") << endl;\n    return 0;\n}\n",
                    "Generated interactive C++20 Even/Odd checker.",
                ))
            return _spec((
                "#include <iostream>\nusing namespace std;\n\nint main() {\n"
                f"    int num = {n};\n"
                "    cout << num << (num % 2 == 0 ? \" is Even\" : \" is Odd\") << endl;\n    return 0;\n}\n",
                "Generated C++20 Even/Odd checker.",
            ))
        if is_fib:
            n_stmt = "    int n = 0;\n    cout << \"Enter number of terms: \";\n    cin >> n;\n" if wants_input else f"    int n = {min(n, 40)};\n"
            return _spec((
                "#include <iostream>\nusing namespace std;\n\nint main() {\n"
                f"{n_stmt}"
                "    long long a = 0, b = 1;\n"
                "    for (int i = 0; i < n; ++i) {\n"
                "        cout << a << (i + 1 < n ? \" \" : \"\\n\");\n"
                "        long long next = a + b; a = b; b = next;\n"
                "    }\n    return 0;\n}\n",
                "Generated C++20 Fibonacci program.",
            ))
        if is_prime:
            return _spec((
                "#include <iostream>\nusing namespace std;\n\nbool isPrime(int x) {\n"
                "    if (x < 2) return false;\n"
                "    for (int d = 2; d * d <= x; ++d) if (x % d == 0) return false;\n"
                "    return true;\n}\n\nint main() {\n"
                + ("    int x = 0; cout << \"Enter integer: \"; cin >> x;\n    cout << x << (isPrime(x) ? \" is Prime\" : \" is Not Prime\") << endl;\n    return 0;\n}\n"
                   if wants_input
                   else f"    for (int i = 2; i <= {max(n, 30)}; ++i) if (isPrime(i)) cout << i << \" \";\n    cout << endl;\n    return 0;\n}}\n"),
                "Generated C++20 prime program.",
            ))
        if is_fact:
            return _spec((
                "#include <iostream>\nusing namespace std;\n\nint main() {\n"
                + ("    int n = 0; cout << \"Enter n: \"; cin >> n;\n" if wants_input else f"    int n = {min(n, 20)};\n")
                + "    unsigned long long f = 1;\n    for (int i = 2; i <= n; ++i) f *= i;\n"
                "    cout << \"Factorial(\" << n << \") = \" << f << endl;\n    return 0;\n}\n",
                "Generated C++20 factorial program.",
            ))
        if is_pal:
            return _spec((
                "#include <iostream>\n#include <algorithm>\n#include <string>\nusing namespace std;\n\nint main() {\n"
                + ("    string s; cout << \"Enter text: \"; getline(cin >> ws, s);\n" if wants_input else "    string s = \"racecar\";\n")
                + "    string rev = s; reverse(rev.begin(), rev.end());\n"
                "    cout << s << (s == rev ? \" -> Palindrome\" : \" -> Not Palindrome\") << endl;\n    return 0;\n}\n",
                "Generated C++20 palindrome checker.",
            ))
        if is_table:
            return _spec((
                "#include <iostream>\nusing namespace std;\n\nint main() {\n"
                + ("    int n = 0; cout << \"Enter number: \"; cin >> n;\n" if wants_input else f"    int n = {n};\n")
                + "    for (int i = 1; i <= 10; ++i) cout << n << \" x \" << i << \" = \" << (n * i) << \"\\n\";\n    return 0;\n}\n",
                "Generated C++20 multiplication table.",
            ))
        if is_sort:
            return _spec((
                "#include <iostream>\n#include <vector>\n#include <algorithm>\nusing namespace std;\n\nint main() {\n"
                "    vector<int> nums{42, 7, 19, 3, 25, 11};\n"
                "    sort(nums.begin(), nums.end());\n"
                "    for (int x : nums) cout << x << \" \";\n    cout << endl;\n    return 0;\n}\n",
                "Generated C++20 sorting program.",
            ))
        if wants_input:
            return _spec(build_user_input_program("cpp", lower, prompt))
        return (
            "#include <iostream>\n#include <vector>\n#include <numeric>\nusing namespace std;\n\nint main() {\n"
            f"    // {clean_comment}\n"
            "    vector<int> values{1, 2, 3, 4, 5};\n"
            "    int total = accumulate(values.begin(), values.end(), 0);\n"
            "    cout << \"Sum = \" << total << endl;\n    return 0;\n}\n",
            "Generated runnable C++20 program.",
            False,
        )

    if language == "c":
        if is_even_odd:
            return _spec((
                "#include <stdio.h>\n\nint main(void) {\n"
                + ("    int num = 0; printf(\"Enter an integer: \"); if (scanf(\"%d\", &num) != 1) return 1;\n"
                   if wants_input else f"    int num = {n};\n")
                + "    printf(\"%d is %s\\n\", num, (num % 2 == 0) ? \"Even\" : \"Odd\");\n    return 0;\n}\n",
                "Generated C Even/Odd program.",
            ))
        if is_fib:
            return _spec((
                "#include <stdio.h>\n\nint main(void) {\n"
                + ("    int n = 0; printf(\"Enter terms: \"); if (scanf(\"%d\", &n) != 1) return 1;\n"
                   if wants_input else f"    int n = {min(n, 40)};\n")
                + "    long long a = 0, b = 1;\n    for (int i = 0; i < n; i++) {\n"
                "        printf(\"%lld \", a); long long nxt = a + b; a = b; b = nxt;\n    }\n"
                "    printf(\"\\n\");\n    return 0;\n}\n",
                "Generated C Fibonacci program.",
            ))
        if is_fact:
            return _spec((
                "#include <stdio.h>\n\nlong long factorial(int n) { return n <= 1 ? 1 : n * factorial(n - 1); }\n\n"
                f"int main(void) {{\n    printf(\"Factorial(%d) = %lld\\n\", {min(n, 20)}, factorial({min(n, 20)}));\n    return 0;\n}}\n",
                "Generated C factorial program.",
            ))
        if wants_input:
            return _spec(build_user_input_program("c", lower, prompt))
        return (
            "#include <stdio.h>\n\nint main(void) {\n"
            f"    // {clean_comment}\n"
            "    int total = 0;\n"
            f"    for (int i = 1; i <= {min(n, 100)}; i++) total += i;\n"
            "    printf(\"Sum = %d\\n\", total);\n    return 0;\n}\n",
            "Generated runnable C program.",
            False,
        )

    if language == "java":
        if is_even_odd:
            return _spec((
                "import java.util.Scanner;\n\npublic class Main {\n    public static void main(String[] args) {\n"
                + ("        Scanner sc = new Scanner(System.in);\n        System.out.print(\"Enter integer: \");\n        int n = sc.nextInt();\n        sc.close();\n"
                   if wants_input else f"        int n = {n};\n")
                + "        System.out.println(n + (n % 2 == 0 ? \" is Even\" : \" is Odd\"));\n    }\n}\n",
                "Generated Java Even/Odd program.",
            ))
        if is_fib:
            return _spec((
                "public class Main {\n    public static void main(String[] args) {\n"
                f"        int n = {min(n, 40)};\n        long a = 0, b = 1;\n"
                "        for (int i = 0; i < n; i++) {\n            System.out.print(a + \" \");\n"
                "            long nxt = a + b; a = b; b = nxt;\n        }\n        System.out.println();\n    }\n}\n",
                "Generated Java Fibonacci program.",
            ))
        if is_calc and wants_input:
            return _spec((
                "import java.util.Scanner;\n\npublic class Main {\n    public static void main(String[] args) {\n"
                "        Scanner sc = new Scanner(System.in);\n"
                "        System.out.print(\"Enter first number: \");\n        double a = sc.nextDouble();\n"
                "        System.out.print(\"Enter operator (+, -, *, /): \");\n        char op = sc.next().charAt(0);\n"
                "        System.out.print(\"Enter second number: \");\n        double b = sc.nextDouble();\n"
                "        double res = 0;\n"
                "        if (op == '+') res = a + b;\n"
                "        else if (op == '-') res = a - b;\n"
                "        else if (op == '*') res = a * b;\n"
                "        else if (op == '/') res = (b != 0 ? a / b : Double.NaN);\n"
                "        System.out.println(\"Result: \" + res);\n        sc.close();\n    }\n}\n",
                "Generated interactive Java Scanner calculator.",
            ))
        if is_sort:
            return _spec((
                "import java.util.*;\n\npublic class Main {\n    public static void main(String[] args) {\n"
                "        int[] nums = {9, 3, 7, 1, 5};\n        Arrays.sort(nums);\n"
                "        System.out.println(\"Sorted: \" + Arrays.toString(nums));\n    }\n}\n",
                "Generated Java array sorting program.",
            ))
        if wants_input:
            return _spec(build_user_input_program("java", lower, prompt))
        return (
            "public class Main {\n    public static void main(String[] args) {\n"
            f"        // {clean_comment}\n"
            "        int[] vals = {10, 20, 30, 40};\n        int sum = 0;\n"
            "        for (int v : vals) sum += v;\n"
            "        System.out.println(\"Sum: \" + sum);\n    }\n}\n",
            "Generated runnable Java program.",
            False,
        )

    if language in {"javascript", "typescript"}:
        if is_fib:
            fn_sig = f"function fibonacci(count: number = {min(n, 30)}): number[]" if language == "typescript" else f"function fibonacci(count = {min(n, 30)})"
            return _spec((
                f"// {clean_comment}\n{fn_sig} {{\n"
                "  const seq: number[] = [];\n  let a = 0, b = 1;\n"
                "  for (let i = 0; i < count; i++) { seq.push(a); [a, b] = [b, a + b]; }\n"
                "  return seq;\n}\nconsole.log('Fibonacci:', fibonacci());\n",
                f"Generated {language.title()} Fibonacci program.",
            ))
        if is_pal:
            arg = "text: string" if language == "typescript" else "text"
            ret = ": boolean" if language == "typescript" else ""
            return _spec((
                f"function isPalindrome({arg}){ret} {{\n"
                "  const clean = text.toLowerCase().replace(/[^a-z0-9]/g, '');\n"
                "  return clean === clean.split('').reverse().join('');\n}\n"
                "for (const w of ['racecar', 'hello', 'madam']) console.log(w, '->', isPalindrome(w));\n",
                f"Generated {language.title()} palindrome checker.",
            ))
        if wants_input:
            return _spec(build_user_input_program(language, lower, prompt))
        if language == "typescript":
            return (
                f"// {clean_comment}\n"
                "function sumArray(nums: number[]): number {\n"
                "  return nums.reduce((acc, v) => acc + v, 0);\n}\n"
                "const data: number[] = [4, 8, 15, 16, 23, 42];\n"
                "console.log('Array:', data, 'Sum:', sumArray(data));\n",
                "Generated typed TypeScript solution.",
                is_sort,
            )
        return (
            f"// {clean_comment}\n"
            "function solve(nums = [4, 8, 15, 16, 23, 42]) {\n"
            "  const sum = nums.reduce((acc, v) => acc + v, 0);\n"
            "  return { nums, sum };\n}\n"
            "console.log(solve());\n",
            "Generated runnable JavaScript solution.",
            is_sort,
        )

    if language == "go":
        if is_fib:
            return _spec((
                "package main\n\nimport \"fmt\"\n\nfunc main() {\n"
                f"\tn := {min(n, 40)}\n\ta, b := 0, 1\n"
                "\tfor i := 0; i < n; i++ {\n\t\tfmt.Printf(\"%d \", a)\n\t\ta, b = b, a+b\n\t}\n\tfmt.Println()\n}\n",
                "Generated Go Fibonacci program.",
            ))
        if is_prime:
            return _spec((
                "package main\n\nimport \"fmt\"\n\nfunc isPrime(x int) bool {\n"
                "\tif x < 2 { return false }\n"
                "\tfor d := 2; d*d <= x; d++ { if x%d == 0 { return false } }\n\treturn true\n}\n\n"
                f"func main() {{\n\tfor i := 2; i <= {max(n, 30)}; i++ {{ if isPrime(i) {{ fmt.Printf(\"%d \", i) }} }}\n\tfmt.Println()\n}}\n",
                "Generated Go prime finder.",
            ))
        if wants_input:
            return _spec(build_user_input_program("go", lower, prompt))
        return (
            "package main\n\nimport (\n\t\"fmt\"\n\t\"sort\"\n)\n\n"
            f"// {clean_comment}\nfunc main() {{\n"
            "\tnums := []int{21, 5, 13, 2, 8}\n\tsort.Ints(nums)\n"
            "\tfmt.Println(\"Sorted:\", nums)\n}\n",
            "Generated runnable Go program.",
            is_sort,
        )

    if language == "rust":
        if is_fib:
            return _spec((
                f"fn main() {{\n    let n = {min(n, 40)};\n    let (mut a, mut b) = (0u64, 1u64);\n"
                "    for _ in 0..n {\n        print!(\"{} \", a);\n        let nxt = a + b;\n        a = b;\n        b = nxt;\n    }\n    println!();\n}\n",
                "Generated Rust Fibonacci program.",
            ))
        if wants_input:
            return _spec(build_user_input_program("rust", lower, prompt))
        return (
            f"// {clean_comment}\nfn main() {{\n"
            "    let mut nums = vec![34, 12, 9, 55, 2];\n    nums.sort();\n"
            "    let sum: i32 = nums.iter().sum();\n"
            "    println!(\"Sorted: {:?}, Sum: {}\", nums, sum);\n}\n",
            "Generated runnable Rust program.",
            is_sort,
        )

    if language == "ruby":
        if is_fib:
            return _spec((
                f"n = {min(n, 30)}\na, b = 0, 1\nseq = []\n"
                "n.times { seq << a; a, b = b, a + b }\nputs \"Fibonacci: #{seq.inspect}\"\n",
                "Generated Ruby Fibonacci script.",
            ))
        if wants_input:
            return _spec(build_user_input_program("ruby", lower, prompt))
        return (
            f"# {clean_comment}\nnums = [9, 4, 12, 3]\nputs \"Sorted: #{nums.sort.inspect}, Sum: #{nums.sum}\"\n",
            "Generated runnable Ruby script.",
            is_sort,
        )

    if language == "php":
        if is_fib:
            return _spec((
                "<?php\n"
                f"$n = {min(n, 30)};\n$a = 0; $b = 1; $seq = [];\n"
                "for ($i = 0; $i < $n; $i++) { $seq[] = $a; $tmp = $a + $b; $a = $b; $b = $tmp; }\n"
                "echo 'Fibonacci: ' . implode(', ', $seq) . PHP_EOL;\n",
                "Generated PHP Fibonacci script.",
            ))
        if wants_input:
            return _spec(build_user_input_program("php", lower, prompt))
        return (
            f"<?php\n// {clean_comment}\n$nums = [15, 4, 22, 8, 11];\nsort($nums);\n"
            "echo 'Sorted: ' . implode(', ', $nums) . PHP_EOL;\n",
            "Generated runnable PHP script.",
            is_sort,
        )

    if wants_input:
        return _spec(build_user_input_program("bash", lower, prompt))
    return (
        f"#!/usr/bin/env bash\n# {clean_comment}\nfor i in 1 2 3 4 5; do\n  echo \"Item $i\"\ndone\n",
        "Generated runnable Bash script.",
        False,
    )

