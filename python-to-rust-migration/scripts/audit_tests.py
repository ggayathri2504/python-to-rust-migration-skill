#!/usr/bin/env python3
"""Flag ported tests that are missing, ignored, or assert less than the Python original.

Heuristic: matches by function name and counts assertions. A pass does not prove the
assertions are as strong; review them too. Record approved exceptions (one test name per
line) in migration/test-exceptions.txt. Exit 0 pass, 1 findings, 2 nothing to audit.
"""
import argparse, ast, re, sys
from pathlib import Path


def python_tests(root):
    found = {}
    for f in Path(root).rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_"):
                count = 0
                for c in ast.walk(n):
                    if isinstance(c, ast.Assert):
                        count += 1
                    elif isinstance(c, ast.Call):
                        name = getattr(c.func, "attr", getattr(c.func, "id", ""))
                        count += name.startswith("assert") or name == "raises"
                found[n.name] = found.get(n.name, 0) + count
    return found


# comments, raw strings, strings and char literals, matched left to right
LEXEME = re.compile(
    r"""//[^\n]*|/\*.*?\*/|b?r(\#*)".*?"\1|b?"(?:\\.|[^"\\])*"|b?'(?:\\[^']+|[^'\\\n])'""", re.S)


def blank(m):
    return " " if m.group().startswith("/") else '""'


def rust_tests(root):
    found = {}
    pat = re.compile(r"((?:#\[[^\]]*\]\s*)+)(?:pub\s+)?(?:async\s+)?fn\s+(\w+)")
    for f in Path(root).rglob("*.rs"):
        if "target" in f.parts:
            continue
        src = LEXEME.sub(blank, f.read_text())
        for m in pat.finditer(src):
            attrs, name = m.groups()
            if not re.search(r"#\[(?:\w+::)?(?:test|rstest)\b", attrs):
                continue
            start = src.find("{", m.end())
            depth, i = 0, start
            while i < len(src):
                depth += {"{": 1, "}": -1}.get(src[i], 0)
                if depth == 0:
                    break
                i += 1
            n = len(re.findall(r"\bassert\w*!", src[start:i]))
            found[name] = (n, "#[ignore" in attrs)
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--python", required=True)
    ap.add_argument("--rust", required=True)
    ap.add_argument("--exceptions", default="migration/test-exceptions.txt")
    a = ap.parse_args()
    py, rs = python_tests(a.python), rust_tests(a.rust)
    if not py:
        print("no Python tests found: nothing audited")
        return 2
    ex = Path(a.exceptions)
    skip = set(ex.read_text().split()) if ex.exists() else set()
    problems = []
    for name, n in sorted(py.items()):
        if name in skip:
            continue
        if name not in rs:
            problems.append(f"MISSING  {name}")
        elif rs[name][1]:
            problems.append(f"IGNORED  {name}")
        elif rs[name][0] < n or rs[name][0] == 0:
            problems.append(f"WEAKER   {name}: python {n} assertions, rust {rs[name][0]}")
    print("\n".join(problems) or "no findings")
    print(f"{len(py)} python tests, {len(problems)} findings, {len(skip)} exceptions")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())