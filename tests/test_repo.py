"""Checks on the files that are not Python: skills, examples, links, writing rules and personal data."""
import json
import re
import subprocess
import xml.dom.minidom

import pytest
import yaml

from conftest import ROOT

FILES = [ROOT / f for f in subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, text=True,
                                          capture_output=True, check=True).stdout.splitlines()]
FILES = [f for f in FILES if f.is_file() and not f.is_symlink()]
SKILLS = [f for f in FILES if f.name == "SKILL.md"]
MARKDOWN = [f for f in FILES if f.suffix == ".md"]
# Skills are prompts for Claude and hold exact commands, so the writing rules cover the documents only.
DOCS = [f for f in MARKDOWN if f.relative_to(ROOT).parts[0] not in ("skills", "scheduled-tasks", "agents")]


def name(path):
    return str(path.relative_to(ROOT))


@pytest.mark.parametrize("path", SKILLS, ids=name)
def test_skill_header(path):
    header = yaml.safe_load(path.read_text().split("---\n")[1])
    assert header["name"] == path.parent.name
    assert header["description"]


def test_the_agent_that_reads_ads_can_only_read():
    header = yaml.safe_load((ROOT / "agents/ad-scorer.md").read_text().split("---\n")[1])
    assert (header["name"], header["tools"]) == ("ad-scorer", "Read")
    # A cloud run finds an agent only if it is here when the session starts.
    assert (ROOT / ".claude/agents/ad-scorer.md").resolve() == ROOT / "agents/ad-scorer.md"


@pytest.mark.parametrize("path", [f for f in FILES if f.suffix in (".json", ".svg")], ids=name)
def test_file_is_valid(path):
    json.loads(path.read_text()) if path.suffix == ".json" else xml.dom.minidom.parse(str(path))


def test_example_sources_have_what_the_script_reads():
    cfg = json.loads((ROOT / "job-search/triage/sources.example.json").read_text())
    assert {"greenhouse", "lever", "ashby", "amazon", "workday", "linkedin", "title_keep", "title_drop",
            "location_keep", "workday_search_text"} <= cfg.keys()
    assert {"queries", "location", "geo_id", "pages", "max_ads"} <= cfg["linkedin"].keys()


def test_examples_have_every_field_the_skills_name():
    """A skill names a field as `verdicts.apply`. The first part must be in a YAML example, and so must the rest."""
    examples = {}
    for path in (ROOT / "job-search/templates").glob("*.example.yaml"):
        examples.update(yaml.safe_load(path.read_text()))
    text = "\n".join(f.read_text() for f in SKILLS)
    used = {u for u in re.findall(r"`([a-z_]+(?:\.[a-z_]+)+)`", text) if u.split(".")[0] in examples}
    assert {"sheets.application_tracker.id", "sheets.study_tracker.id", "files.inventory"} <= used
    for field in used:
        value = examples
        for part in field.split("."):
            assert part in value, field
            value = value[part]


def test_example_rules_add_up():
    rules = yaml.safe_load((ROOT / "job-search/templates/search.example.yaml").read_text())
    assert sum(part["weight"] for part in rules["scoring"].values()) == 100
    assert all({"name", "score", "label", "fails_if"} <= gate.keys() for gate in rules["gates"])
    skill = (ROOT / "skills/job-triage/SKILL.md").read_text()
    for label in [gate["label"] for gate in rules["gates"]] + [rules["verdicts"]["stretch"]["over_limit_label"]]:
        assert f"`{label}`" in skill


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


def test_job_triage_writes_only_the_interviews_tab_of_the_study_tracker():
    """The tab and its rules are named in the skill, and the tab is in the layout."""
    skill = (ROOT / "skills/job-triage/SKILL.md").read_text()
    layout = (ROOT / "job-search/study-tracker-layout.md").read_text()
    assert "and the `Interviews` tab of the Study Tracker" in skill
    assert "Never write to any other tab of the Study Tracker, and never change the study plan" in skill
    assert "\n## Interviews\n" in layout
