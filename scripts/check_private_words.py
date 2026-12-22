#!/usr/bin/env python3
"""Find private words (your name, city, employers) before they get to a public repository.

Usage:
  check_private_words.py --all     every tracked file
  check_private_words.py --push    the commits in a push, as git gives them to a pre-push hook on stdin

The words are in private-words.txt in ~/job-search (or JOB_SEARCH_HOME), one on each line. # starts a comment.
The output names the place, not the text around it. Standard library only.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path(os.environ.get("JOB_SEARCH_HOME") or Path.home() / "job-search")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout.decode("utf-8", "replace")


def load_words(path):
    lines = (line.split("#")[0].strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line]


def pattern(words):
    """Complete words only, in any case. A space also matches a line of code style: new-york, new_york."""
    parts = (r"[\s_-]+".join(map(re.escape, w.split())) for w in words)
    return re.compile(rf"(?<![^\W_])(?:{'|'.join(parts)})(?![^\W_])", re.I)


def tracked_lines():
    """(place, text) for each line and name of the tracked files."""
    root = Path(git("rev-parse", "--show-toplevel").strip())
    for name in git("-C", str(root), "ls-files", "-z").split("\0"):
        path = root / name
        if not name or not path.is_file():
            continue
        yield f"file name {name}", name
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            yield f"{name}:{n}", line


def pushed_commits(refs):
    """The commits that are new to the remote. Each line of refs: local ref, local id, remote ref, remote id."""
    commits = []
    for line in refs.splitlines():
        local_ref, local, remote_ref, _ = line.split()
        if set(local) == {"0"}:  # the push deletes a branch
            continue
        yield "branch name", f"{local_ref} {remote_ref}"
        commits += git("rev-list", local, "--not", "--remotes").split()
    for commit in dict.fromkeys(commits):
        yield from commit_lines(commit)


def commit_lines(commit):
    """(place, text) for the message, the file names and the added lines of one commit."""
    short = commit[:8]
    yield f"message of {short}", git("show", "-s", "--format=%B", commit)
    diff = git("show", "--format=", "--diff-merges=first-parent", "--no-color", "--no-ext-diff", "--unified=0", commit)
    name = ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            name = line[4:].split("/", 1)[-1]
            yield f"file name in {short}", name
        elif line.startswith("+"):
            yield f"{name} in {short}", line[1:]


def main(args):
    if args not in (["--all"], ["--push"]):
        sys.exit(__doc__)
    path = HOME / "private-words.txt"
    words = load_words(path) if path.is_file() else []
    if not words:
        print(f"Private word check: no words in {path}, so nothing was checked.", file=sys.stderr)
        return 0
    find = pattern(words)
    lines = tracked_lines() if args == ["--all"] else pushed_commits(sys.stdin.read())
    hits = [f"  {place}: {m.group(0)}" for place, text in lines for m in find.finditer(text)]
    if hits:
        print("Private words found:", *dict.fromkeys(hits), sep="\n", file=sys.stderr)
        print("Remove them from each commit that has them. A later commit does not hide them.", file=sys.stderr)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
