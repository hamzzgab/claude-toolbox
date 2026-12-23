#!/usr/bin/env python3
"""Check the title of a pull request, and work out the next version from it.

Usage:
  release.py check "<title>"             fails if the title does not have the correct style
  release.py next "<last tag>" "<title>"  prints the next tag, or nothing if the change needs no release

The style is `type: what changes`, for example `fix: keep ads that have no date`. Standard library only.
"""
import re
import sys

TYPES = {"feat": "minor", "fix": "patch", "perf": "patch",
         "docs": "", "refactor": "", "test": "", "ci": "", "chore": ""}
STYLE = re.compile(rf"(?P<type>{'|'.join(TYPES)})(\([a-z0-9-]+\))?(?P<breaking>!)?: \S.*")
FIRST = "v1.0.0"


def next_tag(last, title):
    """`!` after the type means that users must change something, so it raises the first number."""
    m = STYLE.fullmatch(title)
    if not m or not (m["breaking"] or TYPES[m["type"]]):
        return ""
    if not last:
        return FIRST
    major, minor, patch = map(int, last.lstrip("v").split("."))
    if m["breaking"]:
        return f"v{major + 1}.0.0"
    return f"v{major}.{minor + 1}.0" if TYPES[m["type"]] == "minor" else f"v{major}.{minor}.{patch + 1}"


def main(args):
    if len(args) == 2 and args[0] == "check":
        if STYLE.fullmatch(args[1]):
            return 0
        print(f"Wrong title: {args[1]}\nWrite `type: what changes`. The type is one of: {', '.join(TYPES)}.",
              file=sys.stderr)
        return 1
    if len(args) == 3 and args[0] == "next":
        print(next_tag(args[1], args[2]))
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
