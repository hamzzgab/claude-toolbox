"""Tests for the function length and CRAP score check."""
import ast
import json

import pytest

import check_functions as cf


def score(source, executed=(), missing=()):
    return next(cf.measure("x.py", source, set(executed), set(missing)))


@pytest.mark.parametrize("body,expected", [
    ("pass", 1),
    ("if a and b or c: pass", 4),
    ("return [x for x in y if x]", 3),
    ("for x in y:\n  while x: pass", 3),
    ("try: pass\n except E: pass", 2),
    ("return a if b else c", 2),
])
def test_complexity(body, expected):
    source = "def f():\n " + body.replace("\n  ", "\n   ")
    assert cf.complexity(ast.parse(source).body[0]) == expected


def test_crap_falls_as_coverage_rises():
    source = "def f(a):\n    if a:\n        return 1\n    return 2\n"
    assert score(source, missing=[2, 3, 4]).crap == 6      # 2 ** 2 + 2
    assert score(source, executed=[2, 3, 4]).crap == 2     # complexity only
    assert score(source, executed=[2, 4], missing=[3]).coverage == pytest.approx(2 / 3)


def test_length_counts_the_whole_function():
    assert score('def f():\n    """Doc."""\n\n    return 1\n').lines == 4


@pytest.mark.parametrize("args,code,message", [
    ([], 0, "0 over the limits"), (["--max-lines", "2"], 1, "too long"), (["--max-crap", "5"], 1, "high CRAP score")])
def test_main_reports_and_fails(tmp_path, capsys, args, code, message):
    source, report = tmp_path / "x.py", tmp_path / "coverage.json"
    source.write_text("X = 1\n\n\ndef f(a):\n    if a:\n        return 1\n    return 2\n")
    report.write_text(json.dumps({"files": {str(source): {"executed_lines": [1, 4], "missing_lines": [5, 6, 7]}}}))
    assert cf.main([str(report), *args]) == code
    assert message in capsys.readouterr().out


def test_an_empty_report_fails(tmp_path):
    report = tmp_path / "coverage.json"
    report.write_text('{"files": {}}')
    with pytest.raises(SystemExit, match="no files"):
        cf.main([str(report)])
