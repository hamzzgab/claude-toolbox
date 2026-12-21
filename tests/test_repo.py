"""Checks on the files that are not Python: skills, examples, links, writing rules and personal data."""
import json
import re
import subprocess
import xml.dom.minidom

import pytest

from conftest import ROOT

FILES = [ROOT / f for f in subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, text=True,
                                          capture_output=True, check=True).stdout.splitlines()]
FILES = [f for f in FILES if f.is_file() and not f.is_symlink()]
SKILLS = [f for f in FILES if f.name == "SKILL.md"]
MARKDOWN = [f for f in FILES if f.suffix == ".md"]
# Skills are prompts for Claude and hold exact commands, so the writing rules cover the documents only.
DOCS = [f for f in MARKDOWN if f.relative_to(ROOT).parts[0] not in ("skills", "scheduled-tasks")]


def name(path):
    return str(path.relative_to(ROOT))


@pytest.mark.parametrize("path", SKILLS, ids=name)
def test_skill_header(path):
    header = path.read_text().split("---\n")[1]
    assert re.search(r"^name: (.+)$", header, re.M).group(1) == path.parent.name
    assert re.search(r"^description: \S", header, re.M)


@pytest.mark.parametrize("path", [f for f in FILES if f.suffix in (".json", ".svg")], ids=name)
def test_file_is_valid(path):
    json.loads(path.read_text()) if path.suffix == ".json" else xml.dom.minidom.parse(str(path))


def test_example_sources_have_what_the_script_reads():
    cfg = json.loads((ROOT / "job-search/triage/sources.example.json").read_text())
    assert {"greenhouse", "lever", "ashby", "amazon", "workday", "linkedin", "title_keep", "title_drop",
            "location_keep", "workday_search_text"} <= cfg.keys()
    assert {"queries", "location", "geo_id", "pages", "max_ads"} <= cfg["linkedin"].keys()


def test_example_config_has_every_field_the_skills_name():
    cfg = json.loads((ROOT / "job-search/config.example.json").read_text())
    text = "\n".join(f.read_text() for f in SKILLS)
    used = set(re.findall(r"`(\w+_(?:sheet_id|marker|line|url|pdf_name))`", text))
    assert used and used <= cfg.keys()


@pytest.mark.parametrize("path", MARKDOWN, ids=name)
def test_links_point_to_real_files(path):
    for target in re.findall(r"\]\(([^)#]+)\)", path.read_text()):
        if not target.startswith("http"):
            assert (path.parent / target).exists(), target


@pytest.mark.parametrize("path", FILES, ids=name)
def test_no_personal_data(path):
    text = path.read_text()
    assert not re.findall(r"[\w.+-]+@(?!example\.)[\w-]+\.[a-z]{2,}", text), "email address"
    assert not re.findall(r"spreadsheets/d/[\w-]{20,}|\b1[\w-]{43}\b", text), "Sheet ID"
    assert not re.findall(r"/(?:Users|home)/\w+", text), "home folder path"


def prose(text):
    """Yield the sentences of a document, without code, tables' pipes or link targets."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"`[^`]*`", "CODE", text)
    for line in text.splitlines():
        for cell in line.strip().strip("|").split("|"):
            yield from re.split(r"(?<=[.!?:])\s+", re.sub(r"^\s*(?:[-*#>]+|\d+\.)\s+", "", cell))


@pytest.mark.parametrize("path", DOCS, ids=name)
def test_writing_rules(path):
    problems = []
    for s in prose(path.read_text()):
        if len(s.split()) > 25:
            problems.append(f"{len(s.split())} words: {s}")
        if re.search(r"\w(?:n't|'re|'ll|'ve|'d)\b|\b(?:it|that|there|let|what)'s\b", s, re.I):
            problems.append(f"contraction: {s}")
        if re.search("[\u2013\u2014]| -- ", s):
            problems.append(f"long dash: {s}")
    assert not problems, "\n".join(problems)
