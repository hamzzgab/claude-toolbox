"""The private word check, run on a small repository with a remote."""
import io
import os
import subprocess

import pytest

import check_private_words as cpw
from conftest import ROOT


def git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *args], cwd=repo, text=True,
                          capture_output=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A clone with one pushed commit, and a list of private words outside it."""
    home, remote, clone = tmp_path / "home", tmp_path / "remote.git", tmp_path / "clone"
    home.mkdir()
    (home / "private-words.txt").write_text("# my words\nSpringfield\nAcme Corp  # employer\n\n")
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    subprocess.run(["git", "clone", "-q", str(remote), str(clone)], check=True, capture_output=True)
    monkeypatch.setattr(cpw, "HOME", home)
    monkeypatch.chdir(clone)
    commit(clone, "a.txt", "clean\n", "First")
    git(clone, "push", "-q", "origin", "HEAD:main")
    return clone


def commit(repo, name, text, message):
    (repo / name).write_text(text)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", message)


def push(repo, monkeypatch, branch="refs/heads/work"):
    refs = f"{branch} {git(repo, 'rev-parse', 'HEAD')} {branch} {'0' * 40}\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(refs))
    return cpw.main(["--push", "origin"])


@pytest.mark.parametrize("text,found", [
    ("I live in SPRINGFIELD.", True), ("acme-corp", True), ("acme_corp", True), ("Acme  Corp", True),
    ("springfields", False), ("Acme", False), ("hello", False)])
def test_pattern(text, found):
    assert bool(cpw.pattern(["Springfield", "Acme Corp"]).search(text)) is found


def test_clean_push(repo, monkeypatch):
    commit(repo, "b.txt", "nothing\n", "Second")
    assert push(repo, monkeypatch) == 0


@pytest.mark.parametrize("name,text,message,place", [
    ("b.txt", "in Springfield\n", "Second", "b.txt in "),
    ("springfield.txt", "x\n", "Second", "file name in "),
    ("b.txt", "x\n", "Work for Acme Corp", "message of ")])
def test_push_with_a_private_word(repo, monkeypatch, capsys, name, text, message, place):
    commit(repo, name, text, message)
    assert push(repo, monkeypatch) == 1
    assert place in capsys.readouterr().err


@pytest.mark.parametrize("name,data", [
    ("Acme_Corp_Resume.pdf", b"%PDF\0\1"), ("springfield.md", b""), ("Z\u00fcrich.txt", b"x\n"),
    ("Zu\u0308rich.txt", b"x\n")], ids=["binary", "empty", "accent", "separate accent"])
def test_push_with_a_private_file_name(repo, monkeypatch, capsys, name, data):
    (cpw.HOME / "private-words.txt").write_text("Springfield\nAcme Corp\nZ\u00fcrich\n", encoding="utf-8")
    (repo / name).write_bytes(data)
    commit(repo, "b.txt", "x\n", "Second")
    assert push(repo, monkeypatch) == 1
    assert "file name in " in capsys.readouterr().err


def test_a_rename_to_a_private_name_is_found_and_its_removal_is_not(repo, monkeypatch):
    git(repo, "mv", "a.txt", "springfield.txt")
    git(repo, "commit", "-qm", "Second")
    assert push(repo, monkeypatch) == 1
    git(repo, "push", "-q", "origin", "HEAD:main")
    git(repo, "mv", "springfield.txt", "a.txt")
    git(repo, "commit", "-qm", "Third")
    assert push(repo, monkeypatch) == 0


@pytest.mark.parametrize("data", [b"%PDF\0 Springfield", b"++ Springfield/x\n", b"one\x0cSpringfield\n"],
                         ids=["binary", "plus signs", "form feed"])
def test_push_with_a_private_word_in_odd_content(repo, monkeypatch, data):
    (repo / "c.bin").write_bytes(data)
    commit(repo, "b.txt", "x\n", "Second")
    assert push(repo, monkeypatch) == 1


@pytest.mark.parametrize("data,found", [
    ("x\nin Springfield\n".encode("utf-16"), 1), ("Acme Corp\n".encode("utf-16-be"), 1),
    (b"x\0Springfield\n", 1),  # a NUL between two words
    (b"I work at Acme\nCorp in town\n", 1), (b"# at Acme\r\n# Corp\r\n", 1), ("Acme\nCorp\n".encode("utf-16"), 1),
    (b"Acme\n\nCorp\n", 0), (b"Acme\nCorporal\n", 0)])
def test_utf16_and_names_on_two_lines(repo, monkeypatch, data, found):
    (repo / "c.txt").write_bytes(data)
    commit(repo, "b.txt", "x\n", "Second")
    assert push(repo, monkeypatch) == found
    assert cpw.main(["--all"]) == found


def test_two_new_lines_that_are_not_together(repo, monkeypatch):
    commit(repo, "b.txt", "1\n2\n3\n", "Second")
    git(repo, "push", "-q", "origin", "HEAD:main")
    commit(repo, "b.txt", "1 Acme\n2\nCorp 3\n", "Third")
    assert push(repo, monkeypatch) == 0


def test_a_commit_on_another_remote_is_still_new(repo, monkeypatch, tmp_path):
    subprocess.run(["git", "init", "-q", "--bare", str(tmp_path / "backup.git")], check=True)
    git(repo, "remote", "add", "backup", str(tmp_path / "backup.git"))
    commit(repo, "b.txt", "Springfield\n", "Second")
    git(repo, "push", "-q", "backup", "HEAD:main")
    assert push(repo, monkeypatch) == 1


def test_word_list_with_a_byte_order_mark(repo):
    path = cpw.HOME / "private-words.txt"
    path.write_text("Springfield\n", encoding="utf-8-sig")
    assert cpw.load_words(path) == ["Springfield"]


def test_a_later_commit_does_not_hide_a_word(repo, monkeypatch):
    commit(repo, "b.txt", "Springfield\n", "Second")
    commit(repo, "b.txt", "city\n", "Third")
    assert push(repo, monkeypatch) == 1


def test_branch_name_and_deleted_branch(repo, monkeypatch):
    assert push(repo, monkeypatch, "refs/heads/springfield") == 1
    monkeypatch.setattr("sys.stdin", io.StringIO(f"(delete) {'0' * 40} refs/heads/old {'1' * 40}\n"))
    assert cpw.main(["--push", "origin"]) == 0


def test_all_files(repo, capsys):
    assert cpw.main(["--all"]) == 0
    commit(repo, "b.txt", "one\nSpringfield\n", "Second")
    assert cpw.main(["--all"]) == 1
    assert "b.txt:2: Springfield" in capsys.readouterr().err


def test_no_list_stops_a_push(repo, monkeypatch, capsys):
    (cpw.HOME / "private-words.txt").write_text("# no words yet\n")
    assert push(repo, monkeypatch) == 1
    assert "then push again" in capsys.readouterr().err


def test_no_list_checks_nothing(repo, capsys):
    (cpw.HOME / "private-words.txt").unlink()
    assert cpw.main(["--all"]) == 0
    assert "nothing was checked" in capsys.readouterr().err


def test_wrong_argument():
    with pytest.raises(SystemExit, match="Usage"):
        cpw.main([])


def test_the_hook_stops_a_real_push(repo, tmp_path):
    """Git runs the hook file, with the real script, and refuses the push."""
    commit(repo, "b.txt", "Springfield\n", "Second")
    (repo / "scripts").mkdir()
    (repo / "scripts/check_private_words.py").write_text((ROOT / "scripts/check_private_words.py").read_text())
    result = subprocess.run(["git", "-c", f"core.hooksPath={ROOT / '.githooks'}", "push", "origin", "HEAD:work"],
                            cwd=repo, text=True, capture_output=True,
                            env={"PATH": os.environ["PATH"], "JOB_SEARCH_HOME": str(cpw.HOME)})
    assert result.returncode != 0 and "b.txt in " in result.stderr
    assert git(repo, "ls-remote", "origin", "work") == ""
