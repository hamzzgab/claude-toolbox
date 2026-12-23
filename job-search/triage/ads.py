#!/usr/bin/env python3
"""Keep the text of job ads away from the session that can write to the Sheet and read email.

Usage:
  python3 ads.py split candidates.json [linkedin.json ...]
  python3 ads.py check answers-1.json [answers-2.json ...]

split  Writes one text file for each ad in state/ads, and prints one line for each ad without its text.
       The ad-scorer agent reads the files. It can only read, so an ad that tries to give orders can do nothing.
check  Reads the JSON that ad-scorer returned. It stops if a field has the wrong form, a link, or the start of a
       formula. If all is correct, it prints each row with the key and the link that `split` kept.

Standard library only.
"""
import json
import os
import re
import sys
import textwrap
from pathlib import Path

HOME = Path(os.environ.get("JOB_SEARCH_HOME") or Path.home() / "job-search")
ADS = HOME / "triage" / "state" / "ads"
KEPT = ("key", "company", "title", "location", "posted", "url", "channel", "source", "needs_fetch")
GOOD, BAD = {"Apply", "Stretch", "Maybe"}, {"Skip", "Unreadable"}
LISTS, TEXTS = {"strengths": 3, "gaps": 5}, {"resume": 80, "channel": 60, "reason": 600, "warning": 300}
LINK = re.compile(r"https?:|www\.|\S@\S+\.\w", re.I)


def stop(why):
    sys.exit(f"ads: {why}")


def short(value, limit=120):
    """One line. A stranger wrote the title too, so there is no room for a long message."""
    return " ".join(value.split())[:limit] if isinstance(value, str) else value


def split(files):
    ADS.mkdir(parents=True, exist_ok=True)
    for old in ADS.glob("*.txt"):
        old.unlink()
    jobs, seen = [], set()
    for job in (j for f in files for j in json.loads(Path(f).read_text())["jobs"]):
        if job["key"] not in seen:
            seen.add(job["key"])
            jobs.append(job)
    index = []
    for n, job in enumerate(jobs, 1):
        row = {"n": n, **{k: job.get(k) if k in ("key", "url") else short(job.get(k)) for k in KEPT}}
        index.append(row)
        # Read cuts off very long lines, so each line here is short.
        body = "\n".join(textwrap.fill(p, 200) for p in (job.get("description") or "").splitlines())
        head = "\n".join(f"{k}: {row[k]}" for k in ("company", "title", "location", "posted", "channel"))
        (ADS / f"{n:03}.txt").write_text(f"{head}\n\n{body}\n")
        print(f"{n:03} | {row['company']} | {row['title']} | {row['location']} | {row['posted']} | {row['channel']}"
              + (" | NOT READ" if row["needs_fetch"] else ""))
    (ADS / "index.json").write_text(json.dumps(index, indent=1))
    print(f"{len(index)} ads in {ADS}")


def wrong(a, ns):
    """What is wrong with one answer, or None."""
    fields = {"n", "verdict", "score", *LISTS, *TEXTS}
    if not isinstance(a, dict) or set(a) != fields:
        return f"the fields must be {', '.join(sorted(fields))}"
    if type(a["n"]) is not int or a["n"] not in ns:
        return "no ad has this number"
    if a["verdict"] not in [*GOOD, *BAD]:
        return "the verdict is not in the list"
    if type(a["score"]) is not int or not 0 <= a["score"] <= 100:
        return "the score is not a whole number from 0 to 100"
    for name, most in LISTS.items():
        if not isinstance(a[name], list) or len(a[name]) > most:
            return f"{name} is not a list of at most {most}"
    texts = [(name, t, 300) for name in LISTS for t in a[name]] + [(name, a[name], TEXTS[name]) for name in TEXTS]
    for name, t, limit in texts:
        if not isinstance(t, str) or len(t) > limit:
            return f"{name} is not a text of at most {limit} characters"
        if LINK.search(t) or t.lstrip()[:1] in tuple("=+-@"):
            return f"{name} has a link, an email address or the start of a formula"
    needs = ("strengths", "gaps", "resume", "channel") if a["verdict"] in GOOD else ("reason",)
    empty = [name for name in needs if not a[name]]
    return f"{', '.join(empty)} is empty" if empty else None


def read_answers(file):
    try:
        answers = json.loads(re.sub(r"^```\w*\s*|\s*```$", "", Path(file).read_text().strip()))
    except ValueError as e:
        stop(f"{file} is not JSON: {e}")
    return answers if isinstance(answers, list) else stop(f"{file} is not a list")


def check(files):
    index = {row["n"]: row for row in json.loads((ADS / "index.json").read_text())}
    answers = [a for f in files for a in read_answers(f)]
    problems = [f"answer {i}: {why}" for i, a in enumerate(answers, 1) if (why := wrong(a, index))]
    if problems:
        stop("; ".join(problems))
    numbers = [a["n"] for a in answers]
    if len(set(numbers)) < len(numbers):
        stop("an ad has two answers")
    rows = [{**index[a["n"]], **a, "channel": a["channel"] or index[a["n"]]["channel"]} for a in answers]
    print(json.dumps(rows, indent=1, ensure_ascii=False))
    for n in sorted(set(index) - set(numbers)):
        print(f"MISSING {n:03}: no answer for this ad", file=sys.stderr)


def main(args):
    if args[:1] == ["split"] and len(args) > 1:
        split(args[1:])
    elif args[:1] == ["check"] and len(args) > 1:
        check(args[1:])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
