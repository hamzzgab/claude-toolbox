"""The style of pull request titles, and the version that follows from a title."""
import io

import pytest

import release


@pytest.mark.parametrize("title,code", [
    ("feat: read one more job board", 0), ("fix(triage): keep ads without a date", 0), ("feat!: rename the fields", 0),
    ("Read one more job board", 1), ("feat:no space", 1), ("feature: x", 1), ("Fix: x", 1), ("fix: ", 1)])
def test_check(title, code, capsys):
    assert release.main(["check", title]) == code
    assert ("Wrong title" in capsys.readouterr().err) is bool(code)


@pytest.mark.parametrize("last,title,tag", [
    ("", "fix: x", "v1.0.0"), ("", "docs: x", ""),
    ("v1.2.3", "feat: x", "v1.3.0"), ("v1.2.3", "fix: x", "v1.2.4"), ("v1.2.3", "perf(spend): x", "v1.2.4"),
    ("v1.2.3", "chore!: x", "v2.0.0"), ("v1.9.9", "feat: x", "v1.10.0"),
    ("v1.2.3", "chore: x", ""), ("v1.2.3", "no style", ""), ("v1.2.3", "", ""),
    ("v1.2.3", "docs: x\nfeat: y\nfix: z", "v1.3.0"), ("v1.2.3", "fix: x (#7)\nno style", "v1.2.4"),
    ("v1.2.3", "feat: x\nfix!: y", "v2.0.0")])
def test_next(last, title, tag, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(title))
    assert release.main(["next", last]) == 0
    out, err = capsys.readouterr()
    assert out.strip() == tag
    assert ("::warning::" in err) is ("no style" in title)


def test_wrong_arguments():
    with pytest.raises(SystemExit, match="Usage"):
        release.main(["next"])
