"""Tests for read_projects.py, on small git repositories made here."""
import json
import os
import subprocess

import pytest

import read_projects as rp

ME, OTHER = "me@example.com", "other@example.com"


def commit(repo, email, name, subject, date="2026-01-02T00:00:00"):
    (repo / name).write_text(subject)
    env = {**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date, "GIT_CONFIG_GLOBAL": os.devnull}
    for args in (["add", name], ["-c", "user.name=x", "-c", f"user.email={email}", "commit", "-qm", subject]):
        subprocess.run(["git", "-C", str(repo), *args], check=True, env=env)


@pytest.fixture
def make_repo(tmp_path):
    def make(name, email=ME):
        repo = tmp_path / "code" / name
        repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.email", email], check=True)
        return repo
    return make


def run(capsys, *args):
    rp.main([str(a) for a in args])
    return json.loads(capsys.readouterr().out)


def test_separates_your_work_from_the_work_of_others(make_repo, capsys):
    repo = make_repo("api")
    commit(repo, ME, "a.py", "Add the API")
    commit(repo, OTHER, "b.sql", "Add a table")
    commit(repo, ME, "Makefile", "Cut the build from 9 to 4 minutes", "2026-03-04T00:00:00")
    [p] = run(capsys, repo.parent)["projects"]
    assert (p["your_commits"], p["commits_by_others"]) == (2, 1)
    assert (p["first_commit"], p["last_commit"]) == ("2026-01-02", "2026-03-04")
    assert [c["subject"] for c in p["commits"]] == ["Cut the build from 9 to 4 minutes", "Add the API"]
    assert p["changed_files_by_type"] == {".py": 1, "Makefile": 1}


def test_an_email_must_match_completely(make_repo, capsys):
    repo = make_repo("api")
    commit(repo, "not" + ME, "a.py", "Work of a different person")
    out = run(capsys, repo)
    assert out == {"projects": [], "repositories_without_your_commits": [str(repo.resolve())]}


def test_more_than_one_email_and_a_commit_limit(make_repo, capsys):
    repo = make_repo("api", email="new@example.com")
    commit(repo, ME, "a.py", "One")
    commit(repo, OTHER, "b.py", "Two", "2026-01-03T00:00:00")
    [p] = run(capsys, repo, "--author", ME, "--author", OTHER.upper(), "--commits", 1)["projects"]
    assert (p["your_commits"], p["commits_not_shown"], len(p["commits"])) == (2, 1, 1)


def test_secrets_are_hidden(make_repo, capsys):
    repo = make_repo("api")
    (repo / "README.md").write_text("Run with token=abc123 or ghp_" + "a" * 36 + "\n" + "x" * 9000)
    commit(repo, ME, "a.py", "Set password: hunter2")
    [p] = run(capsys, repo)["projects"]
    assert p["commits"][0]["subject"] == "Set password: [hidden]"
    assert p["readme"].startswith("Run with token=[hidden] or [hidden]")
    assert len(p["readme"]) < rp.README_MAX + 100


def test_other_files_are_never_in_the_output(make_repo, capsys):
    repo = make_repo("api")
    (repo / ".env").write_text("PRIVATE_VALUE")
    commit(repo, ME, "a.py", "Work")
    (repo / "a.py").write_text("SOURCE_CODE")
    out = json.dumps(run(capsys, repo))
    assert "PRIVATE_VALUE" not in out and "SOURCE_CODE" not in out


def test_skips_dependencies_links_and_deep_folders(make_repo, tmp_path):
    keep = make_repo("team/api")
    for name in ("node_modules/lib", ".cache/tool", "a/b/c/deep"):
        make_repo(name)
    outside = tmp_path / "outside"
    subprocess.run(["git", "init", "-q", str(outside)], check=True)
    (tmp_path / "code" / "link").symlink_to(outside)
    assert rp.find_repos(tmp_path / "code") == [keep]


def test_a_repository_without_commits_or_email(make_repo, monkeypatch):
    repo = make_repo("empty", email="")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    assert rp.summarise(repo, [], 5) is None


@pytest.mark.parametrize("folder,message", [("~", "reads too much"), ("/", "reads too much"), ("nope", "Not a folder")])
def test_refuses_a_folder_that_is_too_large_or_missing(folder, message):
    with pytest.raises(SystemExit, match=message):
        rp.main([folder])
