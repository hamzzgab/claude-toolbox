"""Fail if a function is too long or has a high CRAP score.

Usage: python scripts/check_functions.py coverage.json [--max-lines 50] [--max-crap 30]

CRAP = complexity ** 2 * (1 - coverage) ** 3 + complexity. Complex code with few tests scores high.
With full coverage, the score is the complexity. Make coverage.json with `coverage json`.
"""
import argparse
import ast
import json
import sys
from pathlib import Path
from typing import NamedTuple

FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
BRANCH = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.Assert,
          getattr(ast, "match_case", ast.If))  # match needs Python 3.10


class Result(NamedTuple):
    path: str
    name: str
    line: int
    lines: int
    complexity: int
    coverage: float

    @property
    def crap(self):
        return self.complexity ** 2 * (1 - self.coverage) ** 3 + self.complexity


def complexity(func):
    """Cyclomatic complexity: 1, plus 1 for each branch. An inner function counts towards the outer one."""
    total = 1
    for node in ast.walk(func):
        if isinstance(node, BRANCH):
            total += 1
        elif isinstance(node, ast.BoolOp):
            total += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            total += 1 + len(node.ifs)
    return total


def measure(path, source, executed, missing):
    """Yield a Result for each function. Length includes blank lines and the docstring."""
    for func in ast.walk(ast.parse(source)):
        if not isinstance(func, FUNCTION):
            continue
        span = range(func.body[0].lineno, func.end_lineno + 1)
        hit, miss = len(executed.intersection(span)), len(missing.intersection(span))
        covered = hit / (hit + miss) if hit + miss else 1.0
        yield Result(path, func.name, func.lineno, func.end_lineno - func.lineno + 1, complexity(func), covered)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("report", type=Path)
    ap.add_argument("--max-lines", type=int, default=50)
    ap.add_argument("--max-crap", type=float, default=30)
    a = ap.parse_args(argv)
    files = json.loads(a.report.read_text())["files"]
    if not files:
        sys.exit("The coverage report has no files")
    results = [r for path, f in files.items() for r in measure(
        path, Path(path).read_text(), set(f["executed_lines"]), set(f["missing_lines"]))]
    bad = 0
    print(f"{'CRAP':>6} {'complexity':>10} {'coverage':>8} {'lines':>5}  function")
    for r in sorted(results, key=lambda r: (-r.crap, -r.lines)):
        faults = ["too long"] * (r.lines > a.max_lines) + ["high CRAP score"] * (r.crap > a.max_crap)
        bad += bool(faults)
        note = f"  <-- {', '.join(faults)}" if faults else ""
        print(f"{r.crap:6.1f} {r.complexity:10} {r.coverage:8.0%} {r.lines:5}  {r.path}:{r.line} {r.name}{note}")
    print(f"\n{len(results)} functions, {bad} over the limits ({a.max_lines} lines, CRAP {a.max_crap:g})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
