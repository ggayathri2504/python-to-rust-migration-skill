#!/usr/bin/env python3
"""Fail when Python changed since --base and Rust did not. Run in CI during the migration.

A coarse gate: a Rust change does not prove it mirrors the Python one. An approved
exception is a commit message line "Parity-Exempt: <reason>".
"""
import argparse, os, subprocess, sys


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True)
    ap.add_argument("--python", nargs="+", required=True)
    ap.add_argument("--rust", nargs="+", required=True)
    a = ap.parse_args()
    missing = [p for p in a.python + a.rust if not os.path.exists(p)]
    if missing:
        print("path not found:", *missing)
        return 2
    try:
        rng = f"{a.base}...HEAD"
        py = [f for f in git("diff", "--name-only", rng, "--", *a.python).split("\n") if f.endswith(".py")]
        rs = [f for f in git("diff", "--name-only", rng, "--", *a.rust).split("\n")
              if f.endswith((".rs", "Cargo.toml", "Cargo.lock"))]
        log = git("log", "--format=%B", f"{a.base}..HEAD")
    except subprocess.CalledProcessError as e:
        print("git failed:", e.stderr.strip())
        return 2
    if py and not rs:
        if any(l.startswith("Parity-Exempt:") and l[14:].strip() for l in log.split("\n")):
            print("exempted by commit message")
            return 0
        print("Python changed without a Rust change:", *py, sep="\n  ")
        return 1
    print(f"ok ({len(py)} python, {len(rs)} rust files changed; committed changes only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())