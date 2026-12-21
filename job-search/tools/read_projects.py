"""Summarise your own work in the project folders that you name. Read only.

Usage: python3 read_projects.py FOLDER [FOLDER ...] [--author EMAIL ...] [--commits 40]

For each git repository in a folder, print JSON with your commits, your changed files by type, the
number of commits by other people, and the start of the README. The author is the git email of the
repository unless you use --author.

It reads git history and the README only. It does not open other files, change anything or use the
network. Standard library only.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

SKIP = {"node_modules", "venv", ".venv", "vendor", "Library", "dist", "build"}
README_MAX = 1500
SECRET = re.compile(
    r"(?i)\b(?:gh[pousr]_|github_pat_|sk-|xox[abprs]-|AKIA)[\w-]{10,}"
    r"|((?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*)\S+")


def hide_secrets(s):
    return SECRET.sub(lambda m: (m.group(1) or "") + "[hidden]", s)


def git(repo, *args):
    """Output of a git command, or an empty string if it fails."""
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace", check=False)
    return r.stdout if r.returncode == 0 else ""


def find_repos(folder, depth=3):
    """The folder itself if it is a repository, or the repositories up to `depth` levels below it."""
    if (folder / ".git").exists():
        return [folder]
    if depth == 0:
        return []
    below = sorted(d for d in folder.iterdir() if d.is_dir() and not d.is_symlink())
    return [r for d in below if d.name not in SKIP and not d.name.startswith(".")
            for r in find_repos(d, depth - 1)]


def readme(repo):
    for f in sorted(repo.iterdir()):
        if f.name.lower().startswith("readme") and f.is_file() and not f.is_symlink():
            return hide_secrets(f.read_text(errors="replace")[:README_MAX])
    return ""


def my_commits(repo, authors):
    """Your commits, newest first, as (id, date, subject). Merge commits are left out."""
    who = [f"--author=<{re.escape(a)}>" for a in authors]
    log = git(repo, "log", "--all", "--no-merges", "--regexp-ignore-case", "--extended-regexp", *who,
              "--date=short", "--format=%h%x09%ad%x09%s")
    return [tuple(line.split("\t", 2)) for line in log.splitlines()]


def file_types(repo, authors):
    who = [f"--author=<{re.escape(a)}>" for a in authors]
    names = git(repo, "log", "--all", "--no-merges", "--regexp-ignore-case", "--extended-regexp", *who,
                "--name-only", "--format=")
    count = Counter(os.path.splitext(n)[1] or os.path.basename(n) for n in set(names.splitlines()) if n)
    return dict(count.most_common(8))


def summarise(repo, authors, limit):
    """What you did in one repository, or None if it has no commits by you."""
    authors = authors or [a for a in [git(repo, "config", "user.email").strip()] if a]
    mine = my_commits(repo, authors) if authors else []
    if not mine:
        return None
    total = int(git(repo, "rev-list", "--all", "--no-merges", "--count") or 0)
    return {"name": repo.name, "path": str(repo), "first_commit": mine[-1][1], "last_commit": mine[0][1],
            "your_commits": len(mine), "commits_by_others": total - len(mine),
            "changed_files_by_type": file_types(repo, authors),
            "commits": [{"id": i, "date": d, "subject": hide_secrets(s)} for i, d, s in mine[:limit]],
            "commits_not_shown": max(0, len(mine) - limit), "readme": readme(repo)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Summarise your own work in the folders that you name.")
    ap.add_argument("folders", nargs="+", type=Path)
    ap.add_argument("--author", action="append", default=[], help="your git email; repeat it for each address")
    ap.add_argument("--commits", type=int, default=40, help="commits to show for each repository")
    a = ap.parse_args(argv)
    projects, no_work = [], []
    for folder in (f.expanduser().resolve() for f in a.folders):
        if not folder.is_dir():
            sys.exit(f"Not a folder: {folder}")
        if folder in (Path.home().resolve(), Path(folder.anchor)):
            sys.exit(f"Name your project folders. This reads too much: {folder}")
        for repo in find_repos(folder):
            result = summarise(repo, a.author, a.commits)
            if result:
                projects.append(result)
            else:
                no_work.append(str(repo))
    projects.sort(key=lambda p: p["last_commit"], reverse=True)
    print(json.dumps({"projects": projects, "repositories_without_your_commits": no_work}, indent=1,
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
