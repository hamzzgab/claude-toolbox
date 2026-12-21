"""Tests for build_resume.py, on a small docx made here."""
import json
import re
import sys
import zipfile

import pytest

import build_resume

LINK = "https://example.com"


def para(text, bullet=False):
    num = '<w:pPr><w:numPr><w:ilvl w:val="0"/></w:numPr></w:pPr>' if bullet else ""
    return f"<w:p>{num}<w:r><w:t>{text[:3]}</w:t></w:r><w:r><w:t>{text[3:]}</w:t></w:r></w:p>"


@pytest.fixture
def build(tmp_path, monkeypatch):
    base, out = tmp_path / "base.docx", tmp_path / "out.docx"
    body = "".join([para("Engineer with five years"), para("Acme, Engineer"), para("Bullet one", True),
                    para("Bullet two", True), para("Bullet three", True), para("Globex, Developer"),
                    para("Older bullet", True)])
    with zipfile.ZipFile(base, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body>{body}</w:body></w:document>")
        z.writestr("word/_rels/document.xml.rels", f'<Relationships><Relationship Target="{LINK}"/></Relationships>')
        z.writestr("word/styles.xml", "<styles/>")
    before = base.read_bytes()

    def run(spec, start="Acme"):
        cfg, specf = tmp_path / "config.json", tmp_path / "spec.json"
        cfg.write_text(json.dumps({"current_role_marker": start, "previous_role_marker": "Globex"}))
        specf.write_text(json.dumps(spec))
        monkeypatch.setattr(sys, "argv", ["build_resume.py", str(base), str(out), str(specf), "--config", str(cfg)])
        build_resume.main()
        assert base.read_bytes() == before
        with zipfile.ZipFile(out) as z:
            x, rels = z.read("word/document.xml").decode(), z.read("word/_rels/document.xml.rels").decode()
            assert z.read("word/styles.xml") == b"<styles/>"
        texts = ["".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p)) for p in re.findall(r"<w:p>.*?</w:p>", x)]
        return texts, rels

    run.out = out
    return run


def test_replaces_bullets_summary_and_link(build):
    texts, rels = build({"bullets": ["New A & B", "New C"],
                         "replace": [{"starts_with": "Engineer with", "text": "New summary"}],
                         "link": {"from": LINK, "to": LINK + "/?ref=acme"}})
    assert texts == ["New summary", "Acme, Engineer", "New A &amp; B", "New C", "Globex, Developer", "Older bullet"]
    assert f'Target="{LINK}/?ref=acme"' in rels


@pytest.mark.parametrize("spec,start,message", [
    ({"bullets": ["a"]}, "Initech", "role markers"),
    ({"bullets": ["a", "b", "c", "d"]}, "Acme", "the spec has 4"),
    ({"bullets": ["a"], "replace": [{"starts_with": "Nope", "text": "x"}]}, "Acme", "No paragraph starts with"),
    ({"bullets": ["a"], "link": {"from": "https://example.org", "to": "x"}}, "Acme", "Expected exactly one hyperlink"),
])
def test_stops_with_a_clear_error_and_writes_nothing(build, spec, start, message):
    with pytest.raises(SystemExit, match=message):
        build(spec, start)
    assert not build.out.exists()
