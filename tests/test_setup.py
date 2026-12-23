"""Follow SETUP.md in an empty home folder, then use what it installed."""
import json
import os
import re
import subprocess
import sys

import pytest

from conftest import ROOT


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    """An empty home folder after the copy commands in SETUP.md."""
    path = tmp_path_factory.mktemp("home")
    setup = (ROOT / "job-search/SETUP.md").read_text()
    commands = re.search(r"### 1\. Copy the files.*?```bash\n(.*?)```", setup, re.S).group(1)
    subprocess.run(["bash", "-euc", commands], cwd=ROOT, env={**os.environ, "HOME": str(path)}, check=True)
    return path


def run(home, script, *args):
    return subprocess.run([sys.executable, str(home / "job-search" / script), *map(str, args)], cwd=home, text=True,
                          env={**os.environ, "HOME": str(home)}, capture_output=True)


def test_every_skill_is_installed(home):
    expected = {p.parent.name for p in ROOT.glob("skills/*/SKILL.md")}
    assert {p.parent.name for p in home.glob(".claude/skills/*/SKILL.md")} == expected


def test_every_agent_is_installed(home):
    assert {p.name for p in home.glob(".claude/agents/*.md")} == {p.name for p in ROOT.glob("agents/*.md")}


@pytest.mark.parametrize("file", [
    "profile.yaml", "search.yaml", "settings.yaml", "sources.json", "research/work-inventory.md",
    "study/study-plan.md", "docs/sheet-layout.md", "docs/study-tracker-layout.md", "tools/read_projects.py"])
def test_every_file_is_in_its_place(home, file):
    assert (home / "job-search" / file).is_file()


def test_the_installed_scripts_start(home):
    for script in ("triage/fetch_jobs.py", "triage/sheet_check.py", "tools/read_projects.py"):
        result = run(home, script, "--help")
        assert result.returncode == 0, result.stderr


def test_the_script_uses_the_home_of_the_user():
    """The installed script can be a link into a clone. It must not write personal data there."""
    code = "import fetch_jobs; print(fetch_jobs.HOME)"
    env = {**os.environ, "PYTHONPATH": str(ROOT / "job-search/triage"), "HOME": "/somewhere"}
    env.pop("JOB_SEARCH_HOME", None)
    for extra, expected in (({}, "/somewhere/job-search"), ({"JOB_SEARCH_HOME": "/other"}, "/other")):
        out = subprocess.run([sys.executable, "-c", code], env={**env, **extra}, text=True, capture_output=True)
        assert out.stdout.strip() == expected, out.stderr


def test_the_installed_script_finds_duplicates(home):
    seen, ads = home / "seen.json", home / "ads.json"
    seen.write_text('{"keys": ["acme|engineer|1"]}')
    ads.write_text(json.dumps({"jobs": [{"key": "acme|engineer|1"}, {"key": "acme|designer|2"}]}))
    result = run(home, "triage/fetch_jobs.py", "--seen", seen, "--recheck", ads)
    assert result.stdout.split() == ["DUPLICATE", "acme|engineer|1", "NEW", "acme|designer|2"], result.stderr
