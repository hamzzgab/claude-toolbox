"""ads.py: ad text stays in its own files, and only answers with the correct form come back."""
import json

import pytest

import ads

JOB = {"source": "lever", "company": "Acme", "title": "Data Engineer", "location": "Paris", "posted": "2030-01-30",
       "url": "https://x.test/1", "channel": "Lever", "key": "acme|data-engineer|1", "needs_fetch": False,
       "description": "Secret text " + "word " * 1000}
APPLY = {"n": 1, "verdict": "Apply", "score": 82, "strengths": ["Best match: x"], "gaps": ["You meet 5 of 7"],
         "resume": "General", "channel": "Lever", "reason": "", "warning": ""}
SKIP = {**APPLY, "verdict": "Skip", "strengths": [], "gaps": [], "resume": "", "channel": "", "reason": "Wrong tech: x"}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(ads, "ADS", tmp_path / "ads")
    jobs = [JOB, {**JOB, "key": "b|c|2", "title": "Long\n" + "t" * 500, "description": None, "needs_fetch": True}]
    (tmp_path / "c.json").write_text(json.dumps({"jobs": jobs}))
    (tmp_path / "l.json").write_text(json.dumps({"jobs": [JOB]}))
    (tmp_path / "ads").mkdir()
    (tmp_path / "ads/009.txt").write_text("an old ad")
    ads.main(["split", str(tmp_path / "c.json"), str(tmp_path / "l.json")])
    return tmp_path


def answer(folder, *answers, text=None):
    (folder / "a.json").write_text(text if text is not None else json.dumps(answers))
    ads.main(["check", str(folder / "a.json")])


def test_split_prints_no_ad_text(folder, capsys):
    ads.main(["split", str(folder / "c.json"), str(folder / "l.json")])
    out = capsys.readouterr().out
    assert "Secret" not in out and "Secret" not in (folder / "ads/index.json").read_text()
    assert "001 | Acme | Data Engineer | Paris" in out and "NOT READ" in out and "2 ads in" in out
    assert max(map(len, out.splitlines())) < 400  # a long title is cut
    text = (folder / "ads/001.txt").read_text()
    assert "Secret text" in text and max(map(len, text.splitlines())) <= 200
    assert sorted(p.name for p in (folder / "ads").glob("*.txt")) == ["001.txt", "002.txt"]


def test_check_adds_the_key_and_the_link(folder, capsys):
    capsys.readouterr()
    answer(folder, text=f"```json\n{json.dumps([SKIP])}\n```")
    out, err = capsys.readouterr()
    row = json.loads(out)[0]
    assert (row["key"], row["url"], row["channel"], row["reason"]) == (JOB["key"], JOB["url"], "Lever", SKIP["reason"])
    assert err.startswith("MISSING 002")


@pytest.mark.parametrize("change,why", [
    ({"n": 7}, "no ad"), ({"n": [1]}, "no ad"), ({"verdict": "Hire"}, "verdict"), ({"verdict": ["Apply"]}, "verdict"),
    ({"score": 101}, "score"), ({"score": "82"}, "score"), ({"score": True}, "score"), ({"strengths": "x"}, "list"),
    ({"gaps": ["x"] * 6}, "list"), ({"gaps": [{"a": 1}]}, "text"), ({"resume": "x" * 81}, "text"),
    ({"strengths": ["=IMPORTXML(1)"]}, "formula"), ({"warning": "see www.evil.test"}, "link"),
    ({"warning": "write to a@example.com"}, "link"), ({"strengths": []}, "empty"), ({"url": "x"}, "fields")])
def test_check_stops_on_a_wrong_form(folder, change, why):
    with pytest.raises(SystemExit, match=why):
        answer(folder, {**APPLY, **change})


@pytest.mark.parametrize("text,why", [("I scored them", "not JSON"), ("{}", "not a list"),
                                      (json.dumps([APPLY, APPLY]), "two answers"), ("[1]", "fields")])
def test_check_stops_on_a_wrong_answer(folder, text, why):
    with pytest.raises(SystemExit, match=why):
        answer(folder, text=text)


def test_wrong_arguments():
    with pytest.raises(SystemExit, match="Usage"):
        ads.main(["split"])
