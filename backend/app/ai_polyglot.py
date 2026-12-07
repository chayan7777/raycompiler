"""Deep multi-language NLU program & web-snippet synthesizer for Ray AI Coder."""

from __future__ import annotations

import json
import re
from typing import Optional

from .ai_templates import detect_wants_input, extract_number

_TYPO_REPLACEMENTS: list[tuple[str, str]] = [
    (r"\bfab?bon?n?ac+i\b|\bfibo\b", "fibonacci"),
    (r"\bpal[ai]ndrom[e]?\b", "palindrome"),
    (r"\barmst+rong\b", "armstrong"),
    (r"\bcalc+ulat[oe]r\b", "calculator"),
    (r"\bdecim[ea]l\b", "decimal"),
    (r"\bbin[ae]ry\b", "binary"),
    (r"\bfactoreal\b|\bfactoral\b", "factorial"),
    (r"\btic[\s_-]*tac[\s_-]*to[e]?\b", "tic tac toe"),
    (r"\bpyram[yi]d\b", "pyramid"),
    (r"\bdiam[oa]nd\b", "diamond"),
    (r"\bmultipl[ie]cation\b", "multiplication"),
    (r"\btempratur[e]?\b|\btemperaure\b", "temperature"),
    (r"\bcelc[iu]s\b|\bcelsus\b", "celsius"),
    (r"\bfarenheit\b|\bfaherenheit\b", "fahrenheit"),
    (r"\bquicksort\b", "quick sort"),
    (r"\bmergesort\b", "merge sort"),
    (r"\bbubblesort\b", "bubble sort"),
    (r"\binsertionsort\b", "insertion sort"),
    (r"\bselectionsort\b", "selection sort"),
    (r"\blinkedlist\b", "linked list"),
    (r"\bbinarysearch\b", "binary search"),
    (r"\blinearsearch\b", "linear search"),
    (r"\bdijk?stra\b", "dijkstra"),
    (r"\bknapsak\b", "knapsack"),
    (r"\bhangm[ae]n\b", "hangman"),
    (r"\bpasc[ae]l\b", "pascal"),
    (r"\broman\s+numeral\b", "roman numerals"),
    (r"\bav[ge]rage\b|\bavrg\b", "average"),
    (r"\bpercent[ae]ge\b", "percentage"),
]


def normalize_prompt(prompt: str) -> str:
    """Normalize common user typos while preserving identifiers and literals."""
    out = prompt.strip().lower()
    for pattern, repl in _TYPO_REPLACEMENTS:
        out = re.sub(pattern, repl, out)
    return out


def _wrap_function(
    language: str,
    title: str,
    py_code: str,
    cpp_code: str,
    c_code: Optional[str] = None,
    java_code: Optional[str] = None,
    js_code: Optional[str] = None,
    ts_code: Optional[str] = None,
    go_code: Optional[str] = None,
    rust_code: Optional[str] = None,
    ruby_code: Optional[str] = None,
    php_code: Optional[str] = None,
    bash_code: Optional[str] = None,
) -> Optional[tuple[str, str]]:
    mapping = {
        "python": py_code,
        "cpp": cpp_code,
        "c": c_code,
        "java": java_code,
        "javascript": js_code,
        "typescript": ts_code or js_code,
        "go": go_code,
        "rust": rust_code,
        "ruby": ruby_code,
        "php": php_code,
        "bash": bash_code,
    }
    chosen = mapping.get(language)
    if chosen:
        return chosen, f"Generated runnable {title} program."
    # If language doesn't have an exact custom body above, use Python fallback or caller continues
    return None


def _synthesize_converters(language: str, lower: str, prompt: str, wants_input: bool) -> Optional[tuple[str, str]]:
    """Accurately detect A-to-B conversion direction and emit clean multi-language code."""
    # Binary -> Decimal (explicit direction check before Decimal -> Binary!)
    if "binary" in lower and "decimal" in lower:
        bin_to_dec = bool(
            re.search(r"\bbinary\s*(?:to|->|into)\s*decimal\b|\bbin\s*to\s*dec\b", lower)
        )
        dec_to_bin = bool(
            re.search(r"\bdecimal\s*(?:to|->|into)\s*binary\b|\bdec\s*to\s*bin\b", lower)
        )
        if bin_to_dec and not dec_to_bin:
            bin_sample = re.search(r"\b([01]{3,16})\b", prompt)
            sample_bin = bin_sample.group(1) if bin_sample else "101101"
            py = (
                (
                    "binary_str = input('Enter a binary number: ').strip()\n"
                    if wants_input
                    else f"binary_str = '{sample_bin}'\n"
                )
                + "decimal_val = int(binary_str, 2)\n"
                + "print(f'Binary {binary_str} -> Decimal {decimal_val}')\n"
            )
            cpp = (
                "#include <iostream>\n#include <string>\nusing namespace std;\n\n"
                "int main() {\n"
                + ("    string bin; cout << \"Enter binary number: \"; cin >> bin;\n" if wants_input else f"    string bin = \"{sample_bin}\";\n")
                + "    long long dec = 0;\n"
                "    for (char ch : bin) { if (ch == '0' || ch == '1') dec = dec * 2 + (ch - '0'); }\n"
                "    cout << \"Binary \" << bin << \" -> Decimal \" << dec << endl;\n    return 0;\n}\n"
            )
            java = (
                ("import java.util.Scanner;\n\n" if wants_input else "")
                + "public class Main {\n    public static void main(String[] args) {\n"
                + ("        Scanner sc = new Scanner(System.in);\n        System.out.print(\"Enter binary: \");\n        String bin = sc.nextLine().trim();\n        sc.close();\n"
                   if wants_input else f"        String bin = \"{sample_bin}\";\n")
                + "        int dec = Integer.parseInt(bin, 2);\n"
                + "        System.out.println(\"Binary \" + bin + \" -> Decimal \" + dec);\n    }\n}\n"
            )
            js = (
                f"const binaryStr = '{sample_bin}';\nconst decimalVal = parseInt(binaryStr, 2);\nconsole.log(`Binary ${{binaryStr}} -> Decimal ${{decimalVal}}`);\n"
                if not wants_input else
                "const readline = require('readline');\nconst rl = readline.createInterface({ input: process.stdin, output: process.stdout });\nrl.question('Enter binary: ', (ans) => {\n  const b = ans.trim();\n  console.log(`Binary ${b} -> Decimal ${parseInt(b, 2)}`);\n  rl.close();\n});\n"
            )
            c = (
                "#include <stdio.h>\n\nint main(void) {\n"
                + ("    char bin[64]; printf(\"Enter binary: \"); if (scanf(\"%63s\", bin) != 1) return 1;\n"
                   if wants_input else f"    char bin[] = \"{sample_bin}\";\n")
                + "    long long dec = 0;\n    for (int i = 0; bin[i]; i++) if (bin[i] == '0' || bin[i] == '1') dec = dec * 2 + (bin[i] - '0');\n"
                "    printf(\"Binary %s -> Decimal %lld\\n\", bin, dec);\n    return 0;\n}\n"
            )
            go = (
                "package main\n\nimport (\n\t\"fmt\"\n\t\"strconv\"\n)\n\nfunc main() {\n"
                + f"\tbin := \"{sample_bin}\"\n"
                + "\tdec, _ := strconv.ParseInt(bin, 2, 64)\n\tfmt.Printf(\"Binary %s -> Decimal %d\\n\", bin, dec)\n}\n"
            )
            rust = (
                "fn main() {\n"
                + f"    let bin = \"{sample_bin}\";\n"
                + "    let dec = i64::from_str_radix(bin, 2).unwrap_or(0);\n"
                "    println!(\"Binary {} -> Decimal {}\", bin, dec);\n}\n"
            )
            ruby = f"bin = '{sample_bin}'\nputs \"Binary #{{bin}} -> Decimal #{{bin.to_i(2)}}\"\n"
            php = f"<?php\n$bin = '{sample_bin}';\necho \"Binary $bin -> Decimal \" . bindec($bin) . PHP_EOL;\n"
            return _wrap_function(
                language, "Binary to Decimal converter", py, cpp, c, java, js, None, go, rust, ruby, php
            )
        else:
            num = extract_number(prompt, 42)
            py = (
                ("num = int(input('Enter a decimal integer: '))\n" if wants_input else f"num = {num}\n")
                + "print(f'Decimal {num} -> Binary {bin(num)[2:]}')\n"
            )
            cpp = (
                "#include <iostream>\n#include <bitset>\n#include <string>\nusing namespace std;\n\n"
                "int main() {\n"
                + ("    int num = 0; cout << \"Enter decimal integer: \"; cin >> num;\n" if wants_input else f"    int num = {num};\n")
                + "    string b = bitset<32>(num).to_string();\n"
                "    size_t pos = b.find('1');\n"
                "    cout << \"Decimal \" << num << \" -> Binary \" << (pos == string::npos ? \"0\" : b.substr(pos)) << endl;\n    return 0;\n}\n"
            )
            java = (
                f"public class Main {{\n    public static void main(String[] args) {{\n        int num = {num};\n"
                "        System.out.println(\"Decimal \" + num + \" -> Binary \" + Integer.toBinaryString(num));\n    }\n}\n"
            )
            js = f"const num = {num};\nconsole.log(`Decimal ${{num}} -> Binary ${{num.toString(2)}}`);\n"
            go = f"package main\n\nimport \"fmt\"\n\nfunc main() {{\n\tnum := {num}\n\tfmt.Printf(\"Decimal %d -> Binary %b\\n\", num, num)\n}}\n"
            rust = f"fn main() {{\n    let num = {num};\n    println!(\"Decimal {{}} -> Binary {{:b}}\", num, num);\n}}\n"
            ruby = f"num = {num}\nputs \"Decimal #{{num}} -> Binary #{{num.to_s(2)}}\"\n"
            php = f"<?php\n$num = {num};\necho \"Decimal $num -> Binary \" . decbin($num) . PHP_EOL;\n"
            return _wrap_function(
                language, "Decimal to Binary converter", py, cpp, None, java, js, None, go, rust, ruby, php
            )

    if any(k in lower for k in ("km to mile", "kilometer to mile", "miles to km", "mile to km")):
        val = extract_number(prompt, 10)
        if "mile" in lower and lower.find("mile") < lower.find("km"):
            py = (
                ("miles = float(input('Enter distance in miles: '))\n" if wants_input else f"miles = {val}.0\n")
                + "print(f'{miles:g} miles = {miles * 1.60934:.2f} km')\n"
            )
            cpp = f"#include <iostream>\nusing namespace std;\nint main(){{ double m={val}; cout << m << \" miles = \" << m*1.60934 << \" km\" << endl; return 0; }}\n"
            return _wrap_function(language, "Miles to Kilometers converter", py, cpp)
        py = (
            ("km = float(input('Enter distance in km: '))\n" if wants_input else f"km = {val}.0\n")
            + "print(f'{km:g} km = {km * 0.621371:.2f} miles')\n"
        )
        cpp = f"#include <iostream>\nusing namespace std;\nint main(){{ double k={val}; cout << k << \" km = \" << k*0.621371 << \" miles\" << endl; return 0; }}\n"
        return _wrap_function(language, "Kilometers to Miles converter", py, cpp)

    if "hex" in lower and "decimal" in lower:
        num = extract_number(prompt, 255)
        if re.search(r"\bhex\s*(?:to|->)\s*decimal\b", lower):
            py = (
                ("hx = input('Enter hex number: ').strip()\n" if wants_input else "hx = 'FF'\n")
                + "print(f'Hex {hx} -> Decimal {int(hx, 16)}')\n"
            )
            cpp = "#include <iostream>\nusing namespace std;\nint main(){ int v = 0xFF; cout << \"Hex FF -> Decimal \" << v << endl; return 0; }\n"
            return _wrap_function(language, "Hexadecimal to Decimal converter", py, cpp)
        py = (
            ("num = int(input('Enter decimal integer: '))\n" if wants_input else f"num = {num}\n")
            + "print(f'Decimal {num} -> Hex {hex(num)[2:].upper()}')\n"
        )
        cpp = f"#include <iostream>\nusing namespace std;\nint main(){{ int n = {num}; cout << \"Decimal \" << n << \" -> Hex \" << hex << uppercase << n << endl; return 0; }}\n"
        return _wrap_function(language, "Decimal to Hexadecimal converter", py, cpp)

    return None


def _synthesize_games_and_apps(language: str, lower: str, prompt: str, wants_input: bool) -> Optional[tuple[str, str]]:
    """Generate complete runnable games, CLI utilities, and interactive applications."""
    if "tic tac toe" in lower:
        if language == "python":
            if wants_input:
                return (
                    "def print_board(b: list[str]) -> None:\n"
                    "    for r in range(0, 9, 3):\n"
                    "        print(f' {b[r]} | {b[r+1]} | {b[r+2]} ')\n"
                    "        if r < 6:\n"
                    "            print('---+---+---')\n\n"
                    "def check_winner(b: list[str]) -> str | None:\n"
                    "    wins = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]\n"
                    "    for i, j, k in wins:\n"
                    "        if b[i] == b[j] == b[k] and b[i] in ('X', 'O'):\n"
                    "            return b[i]\n"
                    "    return None\n\n"
                    "board = [str(i) for i in range(1, 10)]\n"
                    "turn = 'X'\n"
                    "for step in range(9):\n"
                    "    print_board(board)\n"
                    "    pos = int(input(f'Player {turn}, enter cell (1-9): ')) - 1\n"
                    "    if pos < 0 or pos > 8 or board[pos] in ('X', 'O'):\n"
                    "        print('Invalid move, skipping turn.')\n"
                    "        continue\n"
                    "    board[pos] = turn\n"
                    "    winner = check_winner(board)\n"
                    "    if winner:\n"
                    "        print_board(board)\n"
                    "        print(f'Player {winner} wins!')\n"
                    "        break\n"
                    "    turn = 'O' if turn == 'X' else 'X'\n"
                    "else:\n"
                    "    print_board(board)\n"
                    "    print('Match drawn!')\n",
                    "Generated interactive Python Tic-Tac-Toe game.",
                )
            return (
                "def print_board(board: list[str]) -> None:\n"
                "    for i in range(0, 9, 3):\n"
                "        print(f' {board[i]} | {board[i+1]} | {board[i+2]} ')\n"
                "        if i < 6:\n"
                "            print('---+---+---')\n\n"
                "def check_winner(b: list[str]) -> str | None:\n"
                "    lines = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]\n"
                "    for a, c, d in lines:\n"
                "        if b[a] == b[c] == b[d] and b[a] in ('X', 'O'):\n"
                "            return b[a]\n"
                "    return None\n\n"
                "board = [' ']*9\n"
                "moves = [(0, 'X'), (4, 'O'), (1, 'X'), (8, 'O'), (2, 'X')]\n"
                "for idx, player in moves:\n"
                "    board[idx] = player\n"
                "    winner = check_winner(board)\n"
                "    if winner:\n"
                "        print_board(board)\n"
                "        print(f'Winner: Player {winner}!')\n"
                "        break\n",
                "Generated playable Python Tic-Tac-Toe engine with win detection.",
            )
        if language == "cpp":
            return (
                "#include <iostream>\n#include <vector>\nusing namespace std;\n\n"
                "void showBoard(const vector<char>& b) {\n"
                "    for (int i = 0; i < 9; i += 3) {\n"
                "        cout << \" \" << b[i] << \" | \" << b[i+1] << \" | \" << b[i+2] << \"\\n\";\n"
                "        if (i < 6) cout << \"---+---+---\\n\";\n    }\n}\n\n"
                "char winner(const vector<char>& b) {\n"
                "    int w[8][3] = {{0,1,2},{3,4,5},{6,7,8},{0,3,6},{1,4,7},{2,5,8},{0,4,8},{2,4,6}};\n"
                "    for (auto& r : w) if (b[r[0]] != ' ' && b[r[0]] == b[r[1]] && b[r[1]] == b[r[2]]) return b[r[0]];\n"
                "    return ' ';\n}\n\n"
                "int main() {\n"
                "    vector<char> b(9, ' ');\n"
                "    int cells[] = {0, 4, 1, 8, 2};\n"
                "    char sym[] = {'X', 'O', 'X', 'O', 'X'};\n"
                "    for (int i = 0; i < 5; ++i) {\n"
                "        b[cells[i]] = sym[i];\n"
                "        char win = winner(b);\n"
                "        if (win != ' ') { showBoard(b); cout << \"Winner: \" << win << endl; break; }\n    }\n    return 0;\n}\n",
                "Generated C++ Tic-Tac-Toe game engine.",
            )
        if language in {"javascript", "typescript"}:
            return (
                "const board = Array(9).fill(' ');\n"
                "const wins = [[0,1,2],[3,4,5],[6,7,8],[0,3,6],[1,4,7],[2,5,8],[0,4,8],[2,4,6]];\n"
                "const winner = (b" + (": string[]" if language == "typescript" else "") + ") => {\n"
                "  for (const [a, c, d] of wins) if (b[a] !== ' ' && b[a] === b[c] && b[c] === b[d]) return b[a];\n"
                "  return null;\n};\n"
                "for (const [idx, p] of [[0,'X'],[4,'O'],[1,'X'],[8,'O'],[2,'X']]) {\n"
                "  board[idx] = p;\n  const w = winner(board);\n"
                "  if (w) {\n    console.log(board.slice(0,3).join(' | ') + '\\n' + board.slice(3,6).join(' | ') + '\\n' + board.slice(6,9).join(' | '));\n"
                "    console.log('Winner:', w); break;\n  }\n}\n",
                f"Generated {language.title()} Tic-Tac-Toe engine.",
            )

    if "hangman" in lower:
        if language == "python":
            return (
                "word = 'compiler'\n"
                "guesses = list('ompilerx')\n"
                "guessed = set()\nattempts = 6\n"
                "for ch in guesses:\n"
                "    guessed.add(ch)\n"
                "    if ch not in word: attempts -= 1\n"
                "    state = ' '.join(c if c in guessed else '_' for c in word)\n"
                "    print(f'Guess {ch}: {state} (Lives left: {attempts})')\n"
                "    if all(c in guessed for c in word):\n"
                "        print('You solved the word:', word)\n        break\n",
                "Generated Python Hangman word-guessing game.",
            )

    if "todo" in lower or "to-do" in lower or "task manager" in lower:
        if language == "python":
            return (
                "class TodoList:\n"
                "    def __init__(self) -> None:\n        self.tasks: list[dict] = []\n\n"
                "    def add(self, title: str) -> None:\n        self.tasks.append({'title': title, 'done': False})\n\n"
                "    def complete(self, index: int) -> None:\n"
                "        if 0 <= index < len(self.tasks): self.tasks[index]['done'] = True\n\n"
                "    def show(self) -> None:\n"
                "        for i, t in enumerate(self.tasks, 1):\n"
                "            mark = '[x]' if t['done'] else '[ ]'\n"
                "            print(f'{i}. {mark} {t[\"title\"]}')\n\n"
                "todo = TodoList()\n"
                "todo.add('Design module')\n"
                "todo.add('Write unit tests')\n"
                "todo.add('Deploy release')\n"
                "todo.complete(0)\n"
                "todo.show()\n",
                "Generated Python To-Do list manager.",
            )

    if "quiz" in lower:
        if language == "python":
            return (
                "questions = [\n"
                "    ('What keyword defines a function in Python?', 'def'),\n"
                "    ('What is 7 * 8?', '56'),\n"
                "    ('Which data structure follows LIFO?', 'stack'),\n"
                "]\nscore = 0\n"
                + ("for q, ans in questions:\n    reply = input(q + ' ').strip().lower()\n    if reply == ans: score += 1\n"
                   if wants_input
                   else "sample_answers = ['def', '56', 'stack']\nfor (q, ans), reply in zip(questions, sample_answers):\n    if reply == ans: score += 1\n")
                + "print(f'Final Score: {score}/{len(questions)}')\n",
                "Generated Python Quiz application.",
            )

    if "snake water gun" in lower or "rock paper scissors" in lower:
        is_swg = "snake water gun" in lower
        a, b, c = ("snake", "water", "gun") if is_swg else ("rock", "paper", "scissors")
        wins = (
            "{('snake', 'water'), ('water', 'gun'), ('gun', 'snake')}"
            if is_swg
            else "{('paper', 'rock'), ('scissors', 'paper'), ('rock', 'scissors')}"
        )
        if language == "python":
            return (
                "import random\n\n"
                f"CHOICES = ('{a}', '{b}', '{c}')\n"
                f"WINS = {wins}\n\n"
                "def decide_winner(player: str, cpu: str) -> str:\n"
                "    if player == cpu:\n        return 'Draw'\n"
                "    return 'You win!' if (player, cpu) in WINS else 'Computer wins!'\n\n"
                + (
                    f"while True:\n"
                    f"    choice = input('Choose {a}/{b}/{c} (or q to quit): ').strip().lower()\n"
                    "    if choice == 'q':\n        break\n"
                    "    if choice not in CHOICES:\n"
                    f"        print('Invalid choice. Pick {a}, {b}, or {c}.')\n        continue\n"
                    "    cpu = random.choice(CHOICES)\n"
                    "    print(f'Computer picked: {cpu} -> {decide_winner(choice, cpu)}')\n"
                    if wants_input
                    else (
                        "random.seed(7)\n"
                        "for move in CHOICES:\n"
                        "    cpu = random.choice(CHOICES)\n"
                        "    print(f'You: {move:<8} | CPU: {cpu:<8} -> {decide_winner(move, cpu)}')\n"
                    )
                ),
                f"Generated runnable Python {'Snake Water Gun' if is_swg else 'Rock Paper Scissors'} game.",
            )

    if re.search(r"\batm\b", lower) or ("shopping" in lower and "cart" in lower):
        if re.search(r"\batm\b", lower) and language == "python":
            return (
                "balance = 2500.0\n"
                + ("choice = input('Choose (deposit/withdraw/balance): ').strip().lower()\n"
                   "if choice == 'deposit': balance += float(input('Deposit amount: '))\n"
                   "elif choice == 'withdraw':\n"
                   "    amt = float(input('Withdraw amount: '))\n"
                   "    if amt <= balance: balance -= amt\n"
                   "    else: print('Insufficient funds!')\n"
                   "print(f'Current Balance: ${balance:.2f}')\n"
                   if wants_input else
                   "def withdraw(amt: float) -> None:\n    global balance\n    if amt <= balance: balance -= amt\n"
                   "withdraw(450.0)\nprint(f'Remaining ATM Balance: ${balance:.2f}')\n"),
                "Generated Python ATM simulator.",
            )

    return None


def _synthesize_rich_algorithms(language: str, lower: str, prompt: str, wants_input: bool) -> Optional[tuple[str, str]]:
    """Provide rich algorithms, DP, data structures, ciphers, and patterns across languages."""
    n = extract_number(prompt, 10)

    if any(k in lower for k in ("balanced paren", "valid paren", "balanced bracket", "valid bracket")):
        res = _wrap_function(
            language,
            "Balanced Parentheses Checker",
            (
                "def is_balanced(expr: str) -> bool:\n"
                "    pairs = {')': '(', ']': '[', '}': '{'}\n"
                "    stack: list[str] = []\n"
                "    for ch in expr:\n"
                "        if ch in '([{':\n            stack.append(ch)\n"
                "        elif ch in pairs:\n"
                "            if not stack or stack.pop() != pairs[ch]:\n                return False\n"
                "    return not stack\n\n"
                "for sample in ['({[]})', '([)]', '{[()]}']:\n"
                "    print(f'{sample} -> {is_balanced(sample)}')\n"
            ),
            (
                "#include <iostream>\n#include <stack>\n#include <string>\nusing namespace std;\n\n"
                "bool isBalanced(const string& s) {\n"
                "    stack<char> st;\n"
                "    for (char c : s) {\n"
                "        if (c == '(' || c == '[' || c == '{') st.push(c);\n"
                "        else if (c == ')' || c == ']' || c == '}') {\n"
                "            if (st.empty()) return false;\n"
                "            char top = st.top(); st.pop();\n"
                "            if ((c == ')' && top != '(') || (c == ']' && top != '[') || (c == '}' && top != '{')) return false;\n"
                "        }\n    }\n    return st.empty();\n}\n\n"
                "int main() {\n"
                "    for (const string& t : {\"({[]})\", \"([)]\"})\n"
                "        cout << t << \" -> \" << (isBalanced(t) ? \"Balanced\" : \"Not Balanced\") << endl;\n"
                "    return 0;\n}\n"
            ),
            java_code=(
                "import java.util.*;\n\npublic class Main {\n"
                "    public static boolean isBalanced(String expr) {\n"
                "        Deque<Character> stack = new ArrayDeque<>();\n"
                "        for (char ch : expr.toCharArray()) {\n"
                "            if (ch == '(' || ch == '[' || ch == '{') stack.push(ch);\n"
                "            else if (ch == ')' || ch == ']' || ch == '}') {\n"
                "                if (stack.isEmpty()) return false;\n"
                "                char open = stack.pop();\n"
                "                if ((ch == ')' && open != '(') || (ch == ']' && open != '[') || (ch == '}' && open != '{')) return false;\n"
                "            }\n        }\n        return stack.isEmpty();\n    }\n\n"
                "    public static void main(String[] args) {\n"
                "        for (String s : new String[]{\"({[]})\", \"([)]\"})\n"
                "            System.out.println(s + \" -> \" + isBalanced(s));\n"
                "    }\n}\n"
            ),
            js_code=(
                "function isBalanced(expr) {\n"
                "  const pairs = { ')': '(', ']': '[', '}': '{' };\n"
                "  const stack = [];\n"
                "  for (const ch of expr) {\n"
                "    if ('([{'.includes(ch)) stack.push(ch);\n"
                "    else if (pairs[ch] && stack.pop() !== pairs[ch]) return false;\n"
                "  }\n  return stack.length === 0;\n}\n"
                "for (const s of ['({[]})', '([)]']) console.log(s, '->', isBalanced(s));\n"
            ),
        )
        if res is not None:
            return res

    if "longest common subsequence" in lower or re.search(r"\blcs\b", lower):
        if language == "cpp":
            return (
                "#include <iostream>\n#include <vector>\n#include <string>\n#include <algorithm>\nusing namespace std;\n\n"
                "int lcsLength(const string& a, const string& b) {\n"
                "    int m = a.size(), n = b.size();\n"
                "    vector<vector<int>> dp(m + 1, vector<int>(n + 1, 0));\n"
                "    for (int i = 1; i <= m; ++i)\n"
                "        for (int j = 1; j <= n; ++j)\n"
                "            dp[i][j] = (a[i - 1] == b[j - 1]) ? dp[i - 1][j - 1] + 1 : max(dp[i - 1][j], dp[i][j - 1]);\n"
                "    return dp[m][n];\n}\n\n"
                "int main() {\n"
                "    cout << \"LCS(\\\"ABCBDAB\\\", \\\"BDCAB\\\") = \" << lcsLength(\"ABCBDAB\", \"BDCAB\") << endl;\n"
                "    return 0;\n}\n",
                "Generated C++ Longest Common Subsequence DP solution.",
            )
        if language == "java":
            return (
                "public class Main {\n"
                "    public static int lcsLength(String a, String b) {\n"
                "        int m = a.length(), n = b.length();\n"
                "        int[][] dp = new int[m + 1][n + 1];\n"
                "        for (int i = 1; i <= m; i++) {\n"
                "            for (int j = 1; j <= n; j++) {\n"
                "                dp[i][j] = (a.charAt(i - 1) == b.charAt(j - 1))\n"
                "                    ? dp[i - 1][j - 1] + 1\n"
                "                    : Math.max(dp[i - 1][j], dp[i][j - 1]);\n"
                "            }\n        }\n        return dp[m][n];\n    }\n\n"
                "    public static void main(String[] args) {\n"
                "        System.out.println(\"LCS length = \" + lcsLength(\"ABCBDAB\", \"BDCAB\"));\n"
                "    }\n}\n",
                "Generated Java Longest Common Subsequence DP solution.",
            )

    if "debounce" in lower and language in {"javascript", "typescript"}:
        if language == "typescript":
            return (
                "function debounce<T extends (...args: any[]) => void>(fn: T, delayMs: number): (...args: Parameters<T>) => void {\n"
                "  let timer: ReturnType<typeof setTimeout> | undefined;\n"
                "  return (...args: Parameters<T>) => {\n"
                "    if (timer) clearTimeout(timer);\n"
                "    timer = setTimeout(() => fn(...args), delayMs);\n  };\n}\n\n"
                "const search = debounce((q: string) => console.log('Querying:', q), 60);\n"
                "search('py');\nsearch('pyt');\nsearch('python');\n",
                "Generated typed TypeScript debounce utility.",
            )
        return (
            "function debounce(fn, delayMs) {\n"
            "  let timer = null;\n"
            "  return function (...args) {\n"
            "    clearTimeout(timer);\n"
            "    timer = setTimeout(() => fn.apply(this, args), delayMs);\n  };\n}\n\n"
            "const search = debounce((q) => console.log('Querying:', q), 60);\n"
            "search('r');\nsearch('ra');\nsearch('ray');\n",
            "Generated runnable JavaScript debounce utility.",
        )

    if any(k in lower for k in ("reverse string", "reverse a string")) and language != "python":
        res = _wrap_function(
            language,
            "String Reversal",
            "",
            (
                "#include <iostream>\n#include <algorithm>\n#include <string>\nusing namespace std;\n\nint main() {\n"
                + ("    string s; cout << \"Enter text: \"; getline(cin >> ws, s);\n" if wants_input else "    string s = \"Ray Compiler\";\n")
                + "    reverse(s.begin(), s.end());\n    cout << \"Reversed: \" << s << endl;\n    return 0;\n}\n"
            ),
            c_code=(
                "#include <stdio.h>\n#include <string.h>\n\nint main(void) {\n"
                "    char s[] = \"Ray Compiler\";\n    size_t n = strlen(s);\n"
                "    for (size_t i = 0; i < n / 2; i++) { char t = s[i]; s[i] = s[n - 1 - i]; s[n - 1 - i] = t; }\n"
                "    printf(\"Reversed: %s\\n\", s);\n    return 0;\n}\n"
            ),
            java_code=(
                "public class Main {\n    public static void main(String[] args) {\n"
                "        String text = \"Ray Compiler\";\n"
                "        String reversed = new StringBuilder(text).reverse().toString();\n"
                "        System.out.println(\"Reversed: \" + reversed);\n    }\n}\n"
            ),
            js_code="const text = 'Ray Compiler';\nconsole.log('Reversed:', text.split('').reverse().join(''));\n",
            ts_code="const text: string = 'Ray Compiler';\nconsole.log('Reversed:', text.split('').reverse().join(''));\n",
            go_code=(
                "package main\n\nimport \"fmt\"\n\nfunc reverseString(s string) string {\n"
                "\tr := []rune(s)\n\tfor i, j := 0, len(r)-1; i < j; i, j = i+1, j-1 { r[i], r[j] = r[j], r[i] }\n\treturn string(r)\n}\n\n"
                "func main() { fmt.Println(\"Reversed:\", reverseString(\"Ray Compiler\")) }\n"
            ),
            rust_code=(
                "fn main() {\n    let text = \"Ray Compiler\";\n"
                "    let rev: String = text.chars().rev().collect();\n    println!(\"Reversed: {}\", rev);\n}\n"
            ),
        )
        if res is not None:
            return res

    if ("dijkstra" in lower or "shortest path" in lower) and not any(
        k in lower for k in ("floyd", "warshall", "bellman", "bfs", "unweighted")
    ):
        py = (
            "import heapq\n\n"
            "graph = {'A': [('B', 4), ('C', 2)], 'B': [('C', 5), ('D', 10)], 'C': [('D', 3)], 'D': []}\n"
            "def dijkstra(start: str) -> dict[str, float]:\n"
            "    dist = {node: float('inf') for node in graph}\n    dist[start] = 0\n    pq = [(0, start)]\n"
            "    while pq:\n        d, u = heapq.heappop(pq)\n        if d > dist[u]: continue\n"
            "        for v, w in graph[u]:\n            if d + w < dist[v]:\n                dist[v] = d + w\n                heapq.heappush(pq, (dist[v], v))\n"
            "    return dist\n\nprint('Shortest paths from A:', dijkstra('A'))\n"
        )
        return _wrap_function(language, "Dijkstra shortest-path", py, "")

    if "knapsack" in lower:
        py = (
            "def knapsack(weights: list[int], values: list[int], capacity: int) -> int:\n"
            "    dp = [0] * (capacity + 1)\n"
            "    for w, v in zip(weights, values):\n"
            "        for c in range(capacity, w - 1, -1):\n"
            "            dp[c] = max(dp[c], dp[c - w] + v)\n"
            "    return dp[capacity]\n\n"
            "print('Max Knapsack Value:', knapsack([2, 3, 4, 5], [3, 4, 5, 8], 8))\n"
        )
        cpp = (
            "#include <iostream>\n#include <vector>\nusing namespace std;\n\nint main() {\n"
            "    int W = 8; vector<int> wt{2,3,4,5}, val{3,4,5,8}, dp(W+1, 0);\n"
            "    for (size_t i=0; i<wt.size(); ++i)\n        for (int c=W; c>=wt[i]; --c) dp[c] = max(dp[c], dp[c-wt[i]] + val[i]);\n"
            "    cout << \"Max Value: \" << dp[W] << endl; return 0;\n}\n"
        )
        return _wrap_function(language, "0/1 Knapsack DP", py, cpp)

    if "binary search tree" in lower or re.search(r"\bbst\b", lower):
        py = (
            "class Node:\n    def __init__(self, val: int) -> None:\n        self.val, self.left, self.right = val, None, None\n\n"
            "def insert(root, val: int):\n    if not root: return Node(val)\n"
            "    if val < root.val: root.left = insert(root.left, val)\n    else: root.right = insert(root.right, val)\n    return root\n\n"
            "def inorder(root) -> list[int]:\n    return inorder(root.left) + [root.val] + inorder(root.right) if root else []\n\n"
            "root = None\nfor v in [50, 30, 70, 20, 40, 60, 80]: root = insert(root, v)\nprint('BST Inorder:', inorder(root))\n"
        )
        return _wrap_function(language, "Binary Search Tree", py, "")

    if "tower of hanoi" in lower or "hanoi" in lower:
        disks = min(extract_number(prompt, 3), 6)
        py = (
            "def hanoi(n: int, src: str, aux: str, dst: str) -> None:\n"
            "    if n == 1:\n        print(f'Move disk 1: {src} -> {dst}')\n        return\n"
            "    hanoi(n - 1, src, dst, aux)\n    print(f'Move disk {n}: {src} -> {dst}')\n    hanoi(n - 1, aux, src, dst)\n\n"
            f"hanoi({disks}, 'A', 'B', 'C')\n"
        )
        cpp = (
            "#include <iostream>\nusing namespace std;\n"
            "void hanoi(int n, char s, char a, char d){ if(n==0)return; hanoi(n-1,s,d,a); cout<<\"Move \"<<n<<\": \"<<s<<\" -> \"<<d<<\"\\n\"; hanoi(n-1,a,s,d); }\n"
            f"int main(){{ hanoi({disks},'A','B','C'); return 0; }}\n"
        )
        return _wrap_function(language, "Tower of Hanoi", py, cpp)

    if "pascal" in lower and "triangle" in lower:
        rows = min(extract_number(prompt, 6), 12)
        py = (
            f"rows = {rows}\nfor i in range(rows):\n    val = 1\n    line = []\n"
            "    for j in range(i + 1):\n        line.append(str(val))\n        val = val * (i - j) // (j + 1)\n"
            "    print(' '.join(line).center(rows * 3))\n"
        )
        cpp = (
            "#include <iostream>\nusing namespace std;\nint main(){\n"
            f"    int rows = {rows};\n"
            "    for(int i=0;i<rows;i++){ long long val=1; for(int s=0;s<rows-i;s++) cout<<\" \"; for(int j=0;j<=i;j++){ cout<<val<<\" \"; val=val*(i-j)/(j+1); } cout<<\"\\n\"; }\n"
            "    return 0;\n}\n"
        )
        return _wrap_function(language, "Pascal's Triangle", py, cpp)

    if "caesar" in lower or "cipher" in lower:
        shift = extract_number(prompt, 3) % 26
        py = (
            "def caesar(text: str, shift: int) -> str:\n"
            "    out = []\n    for ch in text:\n        if ch.isalpha():\n"
            "            base = ord('A') if ch.isupper() else ord('a')\n"
            "            out.append(chr((ord(ch) - base + shift) % 26 + base))\n"
            "        else: out.append(ch)\n    return ''.join(out)\n\n"
            + ("msg = input('Enter message to encrypt: ')\n" if wants_input else "msg = 'Hello Ray Compiler'\n")
            + f"enc = caesar(msg, {shift})\nprint('Encrypted:', enc)\nprint('Decrypted:', caesar(enc, -{shift}))\n"
        )
        return _wrap_function(language, "Caesar Cipher", py, "")

    if "roman" in lower:
        py = (
            "def int_to_roman(num: int) -> str:\n"
            "    pairs = [(1000,'M'),(900,'CM'),(500,'D'),(400,'CD'),(100,'C'),(90,'XC'),(50,'L'),(40,'XL'),(10,'X'),(9,'IX'),(5,'V'),(4,'IV'),(1,'I')]\n"
            "    res = []\n    for v, sym in pairs:\n        while num >= v: res.append(sym); num -= v\n    return ''.join(res)\n\n"
            + (f"n = int(input('Enter integer (1-3999): '))\n" if wants_input else f"n = {min(max(n, 1), 3999)}\n")
            + "print(f'{n} -> {int_to_roman(n)}')\n"
        )
        return _wrap_function(language, "Integer to Roman numeral converter", py, "")

    if "quadratic" in lower:
        py = (
            "import cmath\n"
            + ("a = float(input('a: '))\nb = float(input('b: '))\nc = float(input('c: '))\n"
               if wants_input else "a, b, c = 1.0, -5.0, 6.0\n")
            + "d = (b ** 2) - (4 * a * c)\n"
            "r1 = (-b - cmath.sqrt(d)) / (2 * a)\n"
            "r2 = (-b + cmath.sqrt(d)) / (2 * a)\n"
            "print(f'Roots of {a}x^2 + {b}x + {c} = 0:', r1, 'and', r2)\n"
        )
        return _wrap_function(language, "Quadratic Equation Solver", py, "")

    if "armstrong" in lower and language != "python":
        cpp = (
            "#include <iostream>\n#include <cmath>\nusing namespace std;\n\nbool isArmstrong(int num) {\n"
            "    int tmp = num, digits = 0, sum = 0;\n    while (tmp) { digits++; tmp /= 10; }\n    tmp = num;\n"
            "    while (tmp) { sum += (int)pow(tmp % 10, digits); tmp /= 10; }\n    return sum == num;\n}\n\n"
            "int main() {\n"
            + ("    int n; cout << \"Enter number: \"; cin >> n;\n" if wants_input else "    int n = 153;\n")
            + "    cout << n << (isArmstrong(n) ? \" is Armstrong\" : \" is Not Armstrong\") << endl; return 0;\n}\n"
        )
        java = (
            "public class Main {\n    static boolean isArmstrong(int n) {\n"
            "        String s = String.valueOf(Math.abs(n)); int sum = 0;\n"
            "        for (char c : s.toCharArray()) sum += Math.pow(c - '0', s.length());\n"
            "        return sum == n;\n    }\n    public static void main(String[] args) {\n"
            "        int n = 153;\n        System.out.println(n + (isArmstrong(n) ? \" is Armstrong\" : \" is Not Armstrong\"));\n    }\n}\n"
        )
        js = "const isArmstrong = (n) => {\n  const d = String(Math.abs(n)).split('');\n  return d.reduce((a, c) => a + Number(c) ** d.length, 0) === n;\n};\nconsole.log(153, isArmstrong(153));\n"
        return _wrap_function(language, "Armstrong number checker", "", cpp, None, java, js)

    if (
        any(k in lower for k in ("diamond", "pyramid", "triangle pattern", "star pattern", "hollow square"))
        or ("floyd" in lower and "warshall" not in lower)
    ) and language != "python":
        rows = min(extract_number(prompt, 5), 15)
        if language == "cpp":
            if "floyd" in lower and "warshall" not in lower:
                return (
                    "#include <iostream>\nusing namespace std;\nint main(){\n"
                    f"    int rows={rows}, num=1;\n    for(int i=1;i<=rows;++i){{ for(int j=1;j<=i;++j) cout<<num++<<\" \"; cout<<\"\\n\"; }}\n"
                    "    return 0;\n}\n",
                    "Generated C++ Floyd's triangle program.",
                )
            diamond_half = (
                "    for (int i = rows - 1; i >= 1; --i) {\n"
                "        cout << string(rows - i, ' ') << string(2 * i - 1, '*') << '\\n';\n    }\n"
                if "diamond" in lower else ""
            )
            return (
                "#include <iostream>\n#include <string>\nusing namespace std;\n\nint main() {\n"
                + ("    int rows; cout << \"Enter rows: \"; cin >> rows;\n" if wants_input else f"    int rows = {rows};\n")
                + "    for (int i = 1; i <= rows; ++i) {\n"
                "        cout << string(rows - i, ' ') << string(2 * i - 1, '*') << '\\n';\n    }\n"
                + diamond_half
                + "    return 0;\n}\n",
                f"Generated C++ {'diamond' if 'diamond' in lower else 'pyramid'} pattern.",
            )
        if language == "java":
            return (
                "public class Main {\n    public static void main(String[] args) {\n"
                f"        int rows = {rows};\n"
                "        for (int i = 1; i <= rows; i++) System.out.println(\" \".repeat(rows - i) + \"*\".repeat(2 * i - 1));\n"
                + ("        for (int i = rows - 1; i >= 1; i--) System.out.println(\" \".repeat(rows - i) + \"*\".repeat(2 * i - 1));\n" if "diamond" in lower else "")
                + "    }\n}\n",
                f"Generated Java {'diamond' if 'diamond' in lower else 'pyramid'} pattern.",
            )
        if language in {"javascript", "typescript"}:
            return (
                f"const rows = {rows};\nfor (let i = 1; i <= rows; i++) console.log(' '.repeat(rows - i) + '*'.repeat(2 * i - 1));\n"
                + ("for (let i = rows - 1; i >= 1; i--) console.log(' '.repeat(rows - i) + '*'.repeat(2 * i - 1));\n" if "diamond" in lower else ""),
                f"Generated {language.title()} star pattern.",
            )

    if language == "python":
        rows = min(extract_number(prompt, 5), 15)
        if "floyd" in lower and "warshall" not in lower:
            return (
                f"rows = {rows}\nnum = 1\n"
                "for i in range(1, rows + 1):\n"
                "    row_vals = [str(num + j) for j in range(i)]\n"
                "    num += i\n"
                "    print(' '.join(row_vals))\n",
                "Generated Python Floyd's triangle program.",
            )
        if "hollow" in lower and ("square" in lower or "rectangle" in lower or "box" in lower):
            return (
                f"n = {rows}\n"
                "for i in range(n):\n"
                "    if i == 0 or i == n - 1:\n"
                "        print('* ' * n)\n"
                "    else:\n"
                "        print('* ' + '  ' * (n - 2) + '*')\n",
                "Generated Python hollow square pattern.",
            )
        if "prime factor" in lower:
            expr = "int(input('Enter integer: '))" if wants_input else str(extract_number(prompt, 84))
            return (
                "def prime_factors(n: int) -> list[int]:\n"
                "    factors, d = [], 2\n"
                "    while d * d <= n:\n"
                "        while n % d == 0:\n"
                "            factors.append(d)\n"
                "            n //= d\n"
                "        d += 1\n"
                "    if n > 1:\n        factors.append(n)\n"
                "    return factors\n\n"
                f"num = {expr}\n"
                "print(f'Prime factors of {num}:', prime_factors(num))\n",
                "Generated Python prime factorization program.",
            )
        if "perfect number" in lower:
            expr = "int(input('Enter positive integer: '))" if wants_input else str(extract_number(prompt, 28))
            return (
                "def is_perfect(n: int) -> bool:\n"
                "    return n > 1 and sum(d for d in range(1, n) if n % d == 0) == n\n\n"
                f"num = {expr}\n"
                "print(f'{num} is', 'a Perfect number.' if is_perfect(num) else 'not a Perfect number.')\n",
                "Generated Python perfect number checker.",
            )
        if "second largest" in lower or "2nd largest" in lower:
            return (
                "nums = [12, 35, 1, 10, 34, 1]\n"
                "unique_sorted = sorted(set(nums), reverse=True)\n"
                "print('Array:', nums)\n"
                "print('Second largest:', unique_sorted[1] if len(unique_sorted) >= 2 else None)\n",
                "Generated Python second-largest finder.",
            )
        if "remove duplicate" in lower or ("unique" in lower and ("list" in lower or "array" in lower)):
            return (
                "items = [4, 2, 7, 2, 9, 4, 1, 7]\n"
                "unique = list(dict.fromkeys(items))\n"
                "print('Original:', items)\n"
                "print('Without duplicates:', unique)\n",
                "Generated Python order-preserving duplicate remover.",
            )
        if "reverse word" in lower:
            expr = "input('Enter a sentence: ')" if wants_input else "'Ray Compiler writes clean code'"
            return (
                f"sentence = {expr}\n"
                "reversed_words = ' '.join(sentence.split()[::-1])\n"
                "print('Original:', sentence)\n"
                "print('Reversed words:', reversed_words)\n",
                "Generated Python word-order sentence reverser.",
            )
        if "kadane" in lower or "maximum subarray" in lower or "max subarray" in lower:
            return (
                "def max_subarray(nums: list[int]) -> int:\n"
                "    best = cur = nums[0]\n"
                "    for x in nums[1:]:\n"
                "        cur = max(x, cur + x)\n"
                "        best = max(best, cur)\n"
                "    return best\n\n"
                "arr = [-2, 1, -3, 4, -1, 2, 1, -5, 4]\n"
                "print('Max subarray sum:', max_subarray(arr))\n",
                "Generated Python Kadane's Maximum Subarray solution.",
            )
        if "valid parentheses" in lower or "balanced bracket" in lower or "balanced parentheses" in lower:
            return (
                "def is_valid_brackets(s: str) -> bool:\n"
                "    pairs = {')': '(', ']': '[', '}': '{'}\n"
                "    stack = []\n"
                "    for ch in s:\n"
                "        if ch in '([{': stack.append(ch)\n"
                "        elif ch in pairs:\n"
                "            if not stack or stack.pop() != pairs[ch]: return False\n"
                "    return not stack\n\n"
                "for sample in ['({[]})', '([)]', '{[()]}']:\n"
                "    print(sample, '->', is_valid_brackets(sample))\n",
                "Generated Python balanced brackets validator.",
            )
        if "lru cache" in lower or "lru_cache" in lower:
            return (
                "from collections import OrderedDict\n\n"
                "class LRUCache:\n"
                "    def __init__(self, cap: int = 2) -> None:\n"
                "        self.cap = cap\n        self.data: OrderedDict[int, int] = OrderedDict()\n\n"
                "    def get(self, key: int) -> int:\n"
                "        if key not in self.data: return -1\n"
                "        self.data.move_to_end(key)\n        return self.data[key]\n\n"
                "    def put(self, key: int, val: int) -> None:\n"
                "        if key in self.data: self.data.move_to_end(key)\n"
                "        self.data[key] = val\n"
                "        if len(self.data) > self.cap: self.data.popitem(last=False)\n\n"
                "cache = LRUCache(2)\ncache.put(1, 100); cache.put(2, 200)\n"
                "print('get(1):', cache.get(1)); cache.put(3, 300)\n"
                "print('get(2) after eviction:', cache.get(2))\n",
                "Generated Python OrderedDict LRU Cache implementation.",
            )
        if "longest word" in lower:
            expr = "input('Enter a sentence: ')" if wants_input else "'Intelligent compiler builds reliable software fast'"
            return (
                f"text = {expr}\n"
                "words = [w.strip('.,!?') for w in text.split() if w.strip('.,!?')]\n"
                "longest = max(words, key=len) if words else ''\n"
                "print('Longest word:', longest, '| Length:', len(longest))\n",
                "Generated Python longest-word finder.",
            )
        if "topper" in lower or ("student" in lower and ("dict" in lower or "dictionary" in lower or "marks" in lower)):
            return (
                "scores = {'Ava': 94, 'Liam': 88, 'Maya': 98, 'Noah': 91}\n"
                "topper = max(scores, key=scores.get)\n"
                "print('Student Scores:', scores)\n"
                "print(f'Topper: {topper} ({scores[topper]})')\n",
                "Generated Python student dictionary & topper finder.",
            )

    if any(k in lower for k in ("bubble sort", "merge sort", "insertion sort", "selection sort", "linear search")) and language == "python":
        desc = "desc" in lower or "reverse" in lower
        if "insertion sort" in lower:
            return (
                "def insertion_sort(arr: list[int]) -> list[int]:\n"
                "    a = arr[:]\n    for i in range(1, len(a)):\n        key, j = a[i], i - 1\n"
                f"        while j >= 0 and a[j] {'<' if desc else '>'} key:\n            a[j + 1] = a[j]; j -= 1\n"
                "        a[j + 1] = key\n    return a\n\nprint('Insertion Sorted:', insertion_sort([12, 11, 13, 5, 6]))\n",
                "Generated Python Insertion Sort implementation.",
            )
        if "selection sort" in lower:
            return (
                "def selection_sort(arr: list[int]) -> list[int]:\n"
                "    a = arr[:]\n    for i in range(len(a)):\n        idx = i\n"
                "        for j in range(i + 1, len(a)):\n"
                f"            if a[j] {'>' if desc else '<'} a[idx]: idx = j\n"
                "        a[i], a[idx] = a[idx], a[i]\n    return a\n\nprint('Selection Sorted:', selection_sort([64, 25, 12, 22, 11]))\n",
                "Generated Python Selection Sort implementation.",
            )
        if "linear search" in lower:
            t_expr = "int(input('Enter target value: '))" if wants_input else "22"
            return (
                "def linear_search(arr: list[int], target: int) -> int:\n"
                "    for idx, val in enumerate(arr):\n"
                "        if val == target: return idx\n"
                "    return -1\n\n"
                f"data = [10, 45, 22, 7, 18]\ntarget = {t_expr}\n"
                "print('Array:', data, '| Index:', linear_search(data, target))\n",
                "Generated Python Linear Search implementation.",
            )
        if "merge sort" in lower:
            return (
                "def merge_sort(arr: list[int]) -> list[int]:\n"
                "    if len(arr) <= 1:\n        return arr\n"
                "    mid = len(arr) // 2\n    left = merge_sort(arr[:mid])\n    right = merge_sort(arr[mid:])\n"
                "    out, i, j = [], 0, 0\n"
                "    while i < len(left) and j < len(right):\n"
                f"        if left[i] {'>=' if desc else '<='} right[j]:\n            out.append(left[i]); i += 1\n"
                "        else:\n            out.append(right[j]); j += 1\n"
                "    return out + left[i:] + right[j:]\n\n"
                "data = [38, 27, 43, 3, 9, 82, 10]\nprint('Sorted:', merge_sort(data))\n",
                "Generated Python Merge Sort implementation.",
            )
        if "bubble sort" in lower:
            return (
                "def bubble_sort(arr: list[int]) -> list[int]:\n"
                "    a = arr[:]\n    for i in range(len(a)):\n        for j in range(len(a) - i - 1):\n"
                f"            if a[j] {'<' if desc else '>'} a[j + 1]:\n                a[j], a[j + 1] = a[j + 1], a[j]\n"
                "    return a\n\nprint('Bubble Sorted:', bubble_sort([64, 34, 25, 12, 22, 11, 90]))\n",
                "Generated Python Bubble Sort implementation.",
            )

    return None


def synthesize_open_ended_program(
    language: str,
    lower: str,
    prompt: str,
    wants_input: bool,
) -> Optional[tuple[str, str]]:
    """Parse novel/arbitrary prompts into structured variables, predicates, classes, functions, or formulas."""
    # 1) Divisibility / Multiples across optional range
    m_div = re.search(r"(?:divisible\s+by|multiple(?:s)?\s+of)\s+(\d+(?:\s*(?:and|,)\s*\d+)?)", lower)
    if m_div and language == "python":
        divs = [int(x) for x in re.findall(r"\d+", m_div.group(1)) if int(x) > 0]
        m_rng = re.search(r"\b(\d{1,4})\s*(?:to|through|-|\.\.|up to|upto)\s*(\d{1,4})\b", lower)
        lo = int(m_rng.group(1)) if m_rng else 1
        hi = int(m_rng.group(2)) if m_rng else extract_number(prompt, 100)
        if divs:
            cond = " and ".join(f"x % {d} == 0" for d in divs)
            return (
                f"matches = [x for x in range({lo}, {hi} + 1) if {cond}]\n"
                f"print(f'Matches ({lo}..{hi}):', matches)\n",
                f"Generated Python filter for numbers divisible by {', '.join(map(str, divs))}.",
            )

    # 2) Dynamic percentage: "15% of 480"
    m_pct = re.search(r"\b(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)\b", lower)
    if m_pct and language == "python":
        pct, val = float(m_pct.group(1)), float(m_pct.group(2))
        return (
            f"pct = {pct}\nvalue = {val}\nres = (pct / 100.0) * value\n"
            "print(f'{pct:g}% of {value:g} = {res:g}')\n",
            f"Generated {pct:g}% percentage calculator.",
        )

    # 3) Explicit class request with attributes: "create a class Car with brand, model, year"
    m_cls = re.search(
        r"\bclass\s+([A-Za-z_][A-Za-z0-9_]*)\s+(?:with|having)\s+([A-Za-z0-9_,\s]+?)(?:\s+and\s+(?:method|func)|\s*$)",
        prompt,
        re.IGNORECASE,
    )
    if m_cls and language == "python":
        cls_name = m_cls.group(1).strip()
        raw_attrs = [a.strip() for a in re.split(r"[,\s]+and\s+|,", m_cls.group(2)) if a.strip()]
        attrs = [re.sub(r"[^a-zA-Z0-9_]", "", a) for a in raw_attrs if a.lower() not in {"a", "an", "the", "fields", "attributes"}]
        attrs = [a for a in attrs if a][:6] or ["name", "value"]
        params = ", ".join(attrs)
        assigns = "\n".join(f"        self.{a} = {a}" for a in attrs)
        repr_fields = ", ".join(f"{a}={{self.{a}!r}}" for a in attrs)
        sample_vals = ", ".join(f"'{a.title()}Sample'" for a in attrs)
        return (
            f"class {cls_name}:\n"
            f"    def __init__(self, {params}) -> None:\n"
            f"{assigns}\n\n"
            "    def summary(self) -> str:\n"
            f"        return f'{cls_name}({repr_fields})'\n\n"
            f"obj = {cls_name}({sample_vals})\n"
            "print(obj.summary())\n",
            f"Generated Python '{cls_name}' class with attributes ({params}).",
        )

    # 4) Named user-input fields: "take input for height and base and calculate area" or "ask user for city, country"
    m_fields = re.search(
        r"(?:input|ask(?:\s+the)?\s+user)\s+(?:for|about)\s+([a-zA-Z0-9_,\s]+?)(?:\s+and\s+(?:calculate|compute|print|find|display|show)\b|$)",
        prompt,
        re.IGNORECASE,
    )
    if m_fields:
        chunks = [c.strip().lower() for c in re.split(r",|\band\b", m_fields.group(1)) if c.strip()]
        fields = [re.sub(r"[^a-z0-9_]+", "_", c).strip("_") for c in chunks]
        fields = [f for f in fields if f and f not in {"the", "a", "an", "your", "user", "details", "values", "inputs"}][:5]
        if fields and language == "python":
            int_hints = ("age", "year", "count", "qty", "roll")
            float_hints = ("price", "cost", "salary", "mark", "score", "height", "weight", "width", "length", "radius", "rate", "amount", "num", "base", "side")
            read_lines = []
            for f in fields:
                if any(h in f for h in int_hints):
                    read_lines.append(f"{f} = int(input('Enter {f.replace('_', ' ')}: '))")
                elif any(h in f for h in float_hints):
                    read_lines.append(f"{f} = float(input('Enter {f.replace('_', ' ')}: '))")
                else:
                    read_lines.append(f"{f} = input('Enter {f.replace('_', ' ')}: ').strip()")
            summary_fmt = " | ".join(f"{f.replace('_', ' ').title()}: {{{f}}}" for f in fields)
            body = "\n".join(read_lines) + f"\nprint(f'{summary_fmt}')\n"
            return body, f"Generated interactive Python program reading {', '.join(fields)}."

    # 5) Range requests for ANY non-Python language too ("print numbers from 1 to 20 in c++/java/js/go/rust")
    m_range = re.search(r"\b(\d{1,4})\s*(?:to|through|-|\.\.)\s*(\d{1,4})\b", lower)
    if m_range and language != "python":
        lo, hi = int(m_range.group(1)), min(int(m_range.group(2)), int(m_range.group(1)) + 500)
        if lo > hi:
            lo, hi = hi, lo
        is_sum = bool(re.search(r"\b(sum|total|add)\b", lower))
        is_even = bool(re.search(r"\beven\b", lower))
        if language == "cpp":
            if is_sum:
                return (
                    "#include <iostream>\nusing namespace std;\nint main(){\n"
                    f"    long long sum=0; for(int i={lo};i<={hi};++i) sum+=i;\n"
                    f"    cout << \"Sum ({lo}..{hi}) = \" << sum << endl; return 0;\n}}\n",
                    f"Generated C++ sum from {lo} to {hi}.",
                )
            cond = "if (i % 2 == 0) " if is_even else ""
            return (
                "#include <iostream>\nusing namespace std;\nint main(){\n"
                f"    for(int i={lo};i<={hi};++i) {cond}cout << i << \" \";\n    cout << endl; return 0;\n}}\n",
                f"Generated C++ loop from {lo} to {hi}.",
            )
        if language == "java":
            return (
                "public class Main {\n    public static void main(String[] args) {\n"
                f"        for (int i = {lo}; i <= {hi}; i++) "
                + ("if (i % 2 == 0) " if is_even else "")
                + "System.out.print(i + \" \");\n        System.out.println();\n    }\n}\n",
                f"Generated Java loop from {lo} to {hi}.",
            )
        if language in {"javascript", "typescript"}:
            return (
                f"const items = [];\nfor (let i = {lo}; i <= {hi}; i++) "
                + ("if (i % 2 === 0) " if is_even else "")
                + "items.push(i);\nconsole.log(items);\n",
                f"Generated {language.title()} range program ({lo}..{hi}).",
            )

    # 6) Explicit custom Matplotlib bar/pie/line data extracted from prompt ("Jan 10, Feb 25, Mar 40")
    if language == "python" and any(k in lower for k in ("matplotlib", "plot", "chart", "graph", "histogram")):
        pairs = re.findall(r"([A-Za-z][A-Za-z0-9_-]{1,18})\s*[:=\s]\s*(\d+(?:\.\d+)?)", prompt)
        if len(pairs) >= 2:
            labels = [p[0] for p in pairs[:12]]
            values = [float(p[1]) for p in pairs[:12]]
            m_title = re.search(r"titled?\s+['\"]?([^'\"]+)['\"]?$", prompt, re.IGNORECASE)
            chart_title = m_title.group(1).strip() if m_title else "Data Visualization"
            return (
                "import matplotlib.pyplot as plt\n\n"
                f"labels = {json.dumps(labels)}\n"
                f"values = {json.dumps(values)}\n\n"
                "plt.figure(figsize=(7.5, 4.5))\n"
                + ("plt.pie(values, labels=labels, autopct='%1.1f%%')\n"
                   if "pie" in lower
                   else "plt.bar(labels, values, color='#22d3ee')\n" if "bar" in lower
                   else "plt.plot(labels, values, marker='o', linewidth=2)\n")
                + f"plt.title({json.dumps(chart_title)})\n"
                + ("plt.grid(True, alpha=0.35)\n" if "pie" not in lower else "")
                + "plt.show()\n",
                f"Generated Matplotlib chart '{chart_title}' from your data.",
            )

    return None


def _synthesize_practical_apps_and_ml(
    language: str,
    lower: str,
    prompt: str,
    wants_input: bool,
) -> Optional[tuple[str, str]]:
    """Synthesize practical real-world utilities, puzzles, statistics, cryptography, and ML workflows."""
    if language != "python":
        return None

    # Cryptographic hashing (SHA-256) / Base64
    if re.search(r"\b(?:sha256|sha-256|hash|hashing|base64)\b", lower):
        msg_expr = "input('Enter text to encode/hash: ')" if wants_input else "'Ray Compiler Studio'"
        if "base64" in lower:
            return (
                "import base64\n\n"
                f"text = {msg_expr}\n"
                "encoded = base64.b64encode(text.encode('utf-8')).decode('ascii')\n"
                "decoded = base64.b64decode(encoded.encode('ascii')).decode('utf-8')\n"
                "print('Original:', text)\n"
                "print('Base64:  ', encoded)\n"
                "print('Decoded: ', decoded)\n",
                "Generated Python Base64 encoder and decoder.",
            )
        return (
            "import hashlib\n\n"
            f"text = {msg_expr}\n"
            "digest = hashlib.sha256(text.encode('utf-8')).hexdigest()\n"
            "print(f'Input:   {text}')\n"
            "print(f'SHA-256: {digest}')\n",
            "Generated Python SHA-256 digest utility.",
        )

    # Password strength analyzer
    if "password" in lower and any(k in lower for k in ("strength", "check", "valid")):
        pw_expr = "input('Enter password to evaluate: ')" if wants_input else "'Ray@2026!Strong'"
        return (
            "import string\n\n"
            "def evaluate_password(pw: str) -> tuple[str, list[str]]:\n"
            "    checks = [\n"
            "        ('At least 8 characters', len(pw) >= 8),\n"
            "        ('Contains uppercase', any(c.isupper() for c in pw)),\n"
            "        ('Contains lowercase', any(c.islower() for c in pw)),\n"
            "        ('Contains digit', any(c.isdigit() for c in pw)),\n"
            "        ('Contains symbol', any(c in string.punctuation for c in pw)),\n"
            "    ]\n"
            "    passed = sum(1 for _, ok in checks if ok)\n"
            "    missing = [label for label, ok in checks if not ok]\n"
            "    rating = 'Strong' if passed == 5 else 'Moderate' if passed >= 3 else 'Weak'\n"
            "    return rating, missing\n\n\n"
            f"password = {pw_expr}\n"
            "rating, issues = evaluate_password(password)\n"
            "print(f'Password Strength: {rating}')\n"
            "if issues:\n"
            "    print('Suggestions:', ', '.join(issues))\n",
            "Generated Python password strength checker.",
        )

    # Statistics: Mean, Median, Mode, Standard Deviation
    if re.search(r"\b(?:mean|median|mode|standard deviation|statistics|variance)\b", lower):
        data_expr = (
            "[float(x) for x in input('Enter numbers separated by spaces: ').replace(',', ' ').split()]"
            if wants_input
            else "[14, 18, 22, 18, 25, 30, 18, 27]"
        )
        return (
            "import statistics\n\n"
            f"data = {data_expr}\n"
            "if not data:\n"
            "    print('No values provided.')\n"
            "else:\n"
            "    print('Data:   ', data)\n"
            "    print('Mean:   ', round(statistics.mean(data), 3))\n"
            "    print('Median: ', statistics.median(data))\n"
            "    print('Mode:   ', statistics.mode(data))\n"
            "    if len(data) > 1:\n"
            "        print('Std Dev:', round(statistics.stdev(data), 3))\n",
            "Generated Python descriptive statistics analyzer.",
        )

    # Scientific Calculator
    if "scientific calculator" in lower:
        return (
            "import math\n\n"
            "def scientific_eval(op: str, value: float) -> float:\n"
            "    ops = {\n"
            "        'sqrt': math.sqrt,\n"
            "        'sin': lambda x: math.sin(math.radians(x)),\n"
            "        'cos': lambda x: math.cos(math.radians(x)),\n"
            "        'tan': lambda x: math.tan(math.radians(x)),\n"
            "        'log10': math.log10,\n"
            "        'ln': math.log,\n"
            "    }\n"
            "    if op not in ops:\n"
            "        raise ValueError(f'Unsupported operation: {op}')\n"
            "    return ops[op](value)\n\n\n"
            + (
                "op = input('Choose operation (sqrt, sin, cos, tan, log10, ln): ').strip().lower()\n"
                "val = float(input('Enter value: '))\n"
                "print(f'{op}({val:g}) = {scientific_eval(op, val):.4f}')\n"
                if wants_input
                else "for op, val in [('sqrt', 144), ('sin', 30), ('cos', 60), ('log10', 1000)]:\n"
                "    print(f'{op}({val}) = {scientific_eval(op, val):.4f}')\n"
            ),
            "Generated Python scientific calculator.",
        )

    # Expense tracker / invoice / shopping cart
    if re.search(r"\b(?:expense tracker|budget|invoice|bill|gst|shopping cart)\b", lower):
        return (
            "class Ledger:\n"
            "    def __init__(self) -> None:\n"
            "        self.entries: list[tuple[str, float]] = []\n\n"
            "    def add_item(self, label: str, amount: float) -> None:\n"
            "        self.entries.append((label, round(amount, 2)))\n\n"
            "    def print_summary(self, tax_pct: float = 0.0) -> None:\n"
            "        subtotal = sum(amt for _, amt in self.entries)\n"
            "        tax = round(subtotal * (tax_pct / 100.0), 2)\n"
            "        for idx, (label, amt) in enumerate(self.entries, 1):\n"
            "            print(f'{idx}. {label:<20} ${amt:>8.2f}')\n"
            "        print('-' * 34)\n"
            "        print(f'Subtotal:              ${subtotal:>8.2f}')\n"
            "        if tax_pct:\n"
            "            print(f'Tax ({tax_pct:g}%):             ${tax:>8.2f}')\n"
            "        print(f'Total:                 ${subtotal + tax:>8.2f}')\n\n\n"
            "ledger = Ledger()\n"
            "ledger.add_item('Cloud Server', 49.00)\n"
            "ledger.add_item('Domain Renewal', 14.50)\n"
            "ledger.add_item('Storage Upgrade', 19.99)\n"
            "ledger.print_summary(tax_pct=8.0)\n",
            "Generated Python ledger and itemized billing calculator.",
        )

    # Calendar / Age / Currency / Countdown Timer
    if "age calculator" in lower or ("calculate" in lower and "age" in lower and "birth" in lower):
        yr_expr = "int(input('Enter birth year (e.g. 2002): '))" if wants_input else str(extract_number(prompt, 2003))
        return (
            "from datetime import date\n\n"
            f"birth_year = {yr_expr}\n"
            "current_year = date.today().year\n"
            "age = current_year - birth_year\n"
            "print(f'Born in {birth_year} -> Approximate Age in {current_year}: {age} years')\n",
            "Generated Python age calculator.",
        )

    if "currency" in lower and "convert" in lower:
        amt_expr = "float(input('Enter amount in USD: '))" if wants_input else "100.0"
        return (
            "RATES_FROM_USD = {\n"
            "    'EUR': 0.92,\n"
            "    'GBP': 0.79,\n"
            "    'INR': 84.50,\n"
            "    'JPY': 152.30,\n"
            "    'CAD': 1.39,\n"
            "}\n\n"
            f"usd = {amt_expr}\n"
            "print(f'Conversions for ${usd:,.2f} USD:')\n"
            "for code, rate in RATES_FROM_USD.items():\n"
            "    print(f'  -> {usd * rate:,.2f} {code}')\n",
            "Generated Python multi-currency converter.",
        )

    if "countdown" in lower or "timer" in lower or "stopwatch" in lower:
        secs = min(extract_number(prompt, 5), 10)
        expr = f"min(int(input('Enter seconds (1-10): ')), 10)" if wants_input else str(secs)
        return (
            "import time\n\n"
            f"seconds = {expr}\n"
            "for remaining in range(seconds, 0, -1):\n"
            "    print(f'T-{remaining}s')\n"
            "    time.sleep(0.15)\n"
            "print('Time is up!')\n",
            "Generated Python countdown timer.",
        )

    if "calendar" in lower:
        yr = extract_number(prompt, 2026)
        return (
            "import calendar\n\n"
            f"year, month = {yr if yr > 100 else 2026}, 12\n"
            "print(calendar.month(year, month))\n",
            "Generated Python calendar printer.",
        )

    # Puzzles & Advanced DP: Sudoku, N-Queens, Spiral Matrix, Coin Change, Permutations
    if "sudoku" in lower:
        return (
            "board = [\n"
            "    [5, 3, 0, 0, 7, 0, 0, 0, 0],\n"
            "    [6, 0, 0, 1, 9, 5, 0, 0, 0],\n"
            "    [0, 9, 8, 0, 0, 0, 0, 6, 0],\n"
            "    [8, 0, 0, 0, 6, 0, 0, 0, 3],\n"
            "    [4, 0, 0, 8, 0, 3, 0, 0, 1],\n"
            "    [7, 0, 0, 0, 2, 0, 0, 0, 6],\n"
            "    [0, 6, 0, 0, 0, 0, 2, 8, 0],\n"
            "    [0, 0, 0, 4, 1, 9, 0, 0, 5],\n"
            "    [0, 0, 0, 0, 8, 0, 0, 7, 9],\n"
            "]\n\n"
            "def valid(r: int, c: int, val: int) -> bool:\n"
            "    if any(board[r][x] == val or board[x][c] == val for x in range(9)):\n"
            "        return False\n"
            "    br, bc = 3 * (r // 3), 3 * (c // 3)\n"
            "    return all(board[br + dr][bc + dc] != val for dr in range(3) for dc in range(3))\n\n"
            "def solve() -> bool:\n"
            "    for r in range(9):\n"
            "        for c in range(9):\n"
            "            if board[r][c] == 0:\n"
            "                for v in range(1, 10):\n"
            "                    if valid(r, c, v):\n"
            "                        board[r][c] = v\n"
            "                        if solve():\n"
            "                            return True\n"
            "                        board[r][c] = 0\n"
            "                return False\n"
            "    return True\n\n\n"
            "if solve():\n"
            "    for row in board:\n"
            "        print(' '.join(map(str, row)))\n",
            "Generated Python 9x9 backtracking Sudoku solver.",
        )

    if "n-queen" in lower or "n queen" in lower:
        q_n = min(max(extract_number(prompt, 4), 4), 8)
        return (
            f"def solve_n_queens(n: int = {q_n}) -> list[list[str]]:\n"
            "    solutions: list[list[str]] = []\n"
            "    cols, diag1, diag2 = set(), set(), set()\n"
            "    board = [['.'] * n for _ in range(n)]\n\n"
            "    def backtrack(r: int) -> None:\n"
            "        if r == n:\n"
            "            solutions.append([''.join(row) for row in board])\n"
            "            return\n"
            "        for c in range(n):\n"
            "            if c in cols or (r - c) in diag1 or (r + c) in diag2:\n"
            "                continue\n"
            "            cols.add(c); diag1.add(r - c); diag2.add(r + c)\n"
            "            board[r][c] = 'Q'\n"
            "            backtrack(r + 1)\n"
            "            board[r][c] = '.'\n"
            "            cols.remove(c); diag1.remove(r - c); diag2.remove(r + c)\n\n"
            "    backtrack(0)\n"
            "    return solutions\n\n\n"
            f"sols = solve_n_queens({q_n})\n"
            f"print(f'Total solutions for {q_n}-Queens:', len(sols))\n"
            "if sols:\n"
            "    print('\\n'.join(sols[0]))\n",
            f"Generated Python {q_n}-Queens backtracking solver.",
        )

    if "spiral" in lower and "matrix" in lower:
        return (
            "def spiral_order(matrix: list[list[int]]) -> list[int]:\n"
            "    top, bottom = 0, len(matrix) - 1\n"
            "    left, right = 0, len(matrix[0]) - 1\n"
            "    out: list[int] = []\n"
            "    while top <= bottom and left <= right:\n"
            "        for c in range(left, right + 1): out.append(matrix[top][c])\n"
            "        top += 1\n"
            "        for r in range(top, bottom + 1): out.append(matrix[r][right])\n"
            "        right -= 1\n"
            "        if top <= bottom:\n"
            "            for c in range(right, left - 1, -1): out.append(matrix[bottom][c])\n"
            "            bottom -= 1\n"
            "        if left <= right:\n"
            "            for r in range(bottom, top - 1, -1): out.append(matrix[r][left])\n"
            "            left += 1\n"
            "    return out\n\n\n"
            "mat = [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12]]\n"
            "print('Spiral Traversal:', spiral_order(mat))\n",
            "Generated Python spiral matrix traversal.",
        )

    if "coin change" in lower or "climbing stairs" in lower or "longest common subsequence" in lower or re.search(r"\blcs\b", lower):
        if "coin change" in lower:
            return (
                "def min_coins(coins: list[int], amount: int) -> int:\n"
                "    dp = [amount + 1] * (amount + 1)\n"
                "    dp[0] = 0\n"
                "    for a in range(1, amount + 1):\n"
                "        for c in coins:\n"
                "            if c <= a:\n"
                "                dp[a] = min(dp[a], dp[a - c] + 1)\n"
                "    return dp[amount] if dp[amount] <= amount else -1\n\n\n"
                "print('Min coins for 11 using [1, 2, 5]:', min_coins([1, 2, 5], 11))\n",
                "Generated Python dynamic-programming Coin Change solution.",
            )
        if "lcs" in lower or "longest common subsequence" in lower:
            return (
                "def lcs(a: str, b: str) -> int:\n"
                "    dp = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]\n"
                "    for i in range(1, len(a) + 1):\n"
                "        for j in range(1, len(b) + 1):\n"
                "            dp[i][j] = dp[i - 1][j - 1] + 1 if a[i - 1] == b[j - 1] else max(dp[i - 1][j], dp[i][j - 1])\n"
                "    return dp[-1][-1]\n\n\n"
                "print('LCS length (\"ABCBDAB\", \"BDCAB\"):', lcs('ABCBDAB', 'BDCAB'))\n",
                "Generated Python Longest Common Subsequence DP solution.",
            )
        return (
            "def climb_stairs(n: int) -> int:\n"
            "    a, b = 1, 1\n"
            "    for _ in range(n):\n"
            "        a, b = b, a + b\n"
            "    return a\n\n\n"
            f"n = {extract_number(prompt, 6)}\n"
            "print(f'Ways to climb {n} stairs:', climb_stairs(n))\n",
            "Generated Python Climbing Stairs DP solution.",
        )

    # Classification / Decision Tree / Random Forest / Iris ML
    if any(k in lower for k in ("random forest", "decision tree", "logistic regression", "classification", "iris")):
        return (
            "from sklearn.datasets import load_iris\n"
            "from sklearn.ensemble import RandomForestClassifier\n"
            "from sklearn.metrics import accuracy_score\n"
            "from sklearn.model_selection import train_test_split\n\n"
            "iris = load_iris()\n"
            "X_train, X_test, y_train, y_test = train_test_split(\n"
            "    iris.data, iris.target, test_size=0.25, random_state=42\n"
            ")\n"
            "clf = RandomForestClassifier(n_estimators=50, random_state=42)\n"
            "clf.fit(X_train, y_train)\n"
            "preds = clf.predict(X_test)\n"
            "print(f'Test Accuracy: {accuracy_score(y_test, preds) * 100:.2f}%')\n"
            "print('Sample predicted classes:', [iris.target_names[i] for i in preds[:5]])\n",
            "Generated scikit-learn Iris RandomForest classifier pipeline.",
        )

    # Chatbot responder
    if "chatbot" in lower:
        return (
            "def reply(message: str) -> str:\n"
            "    text = message.strip().lower()\n"
            "    if any(g in text for g in ('hi', 'hello', 'hey')):\n"
            "        return 'Hello! How can I help you code today?'\n"
            "    if 'time' in text:\n"
            "        from datetime import datetime\n"
            "        return 'Current time: ' + datetime.now().strftime('%H:%M:%S')\n"
            "    if 'python' in text:\n"
            "        return 'Python is awesome for AI, scripts, and data analysis!'\n"
            "    return 'Tell me more about what you want to build!'\n\n\n"
            + (
                "msg = input('You: ')\nprint('Bot:', reply(msg))\n"
                if wants_input
                else "for sample in ['Hello!', 'Tell me about Python', 'What is the time?']:\n"
                "    print(f'You: {sample}\\nBot: {reply(sample)}\\n')\n"
            ),
            "Generated Python rule-based Chatbot responder.",
        )

    return None


def try_polyglot_synthesize(
    language: str,
    prompt: str,
) -> Optional[tuple[str, str]]:
    """Attempt directional converters, games, algorithms, practical apps, or structured open-ended synthesis."""
    lower = normalize_prompt(prompt)
    wants_input = detect_wants_input(lower)

    for builder in (
        _synthesize_converters,
        _synthesize_games_and_apps,
        synthesize_open_ended_program,
        _synthesize_practical_apps_and_ml,
        _synthesize_rich_algorithms,
    ):
        matched = builder(language, lower, prompt, wants_input)
        if matched is not None and matched[0].strip():
            return matched

    return None
