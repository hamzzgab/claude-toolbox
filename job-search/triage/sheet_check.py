#!/usr/bin/env python3
"""Do the exact parts of the job-triage skill: the list of seen jobs and the write lock. No model, no network.

Usage, after Claude reads the tabs of the Application Tracker with get_values:
  python3 sheet_check.py seen --sheet ID --timezone Europe/Paris [--since 2030-01-31T09:30:00]
  python3 sheet_check.py lock --sheet ID --timezone Europe/Paris --run-id RUN

Claude Code keeps each tool result in the transcript of the session, so the script reads the tabs from there
and Claude does not have to copy the rows. That file format is not documented. If a tab is missing, old or cut
off, the script writes nothing and stops with an error. Then do the step by hand, as the skill says.

seen  Reads Triage, Skipped and job. Writes state/seen.json and prints the decisions to queue, the rows
      without an Order value and today's Apply and Stretch rows.
lock  Reads Runs and prints HOLD (your turn to write), WAIT (another run has the lock) or CLAIM AGAIN.

Standard library only.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

HOME = Path(os.environ.get("JOB_SEARCH_HOME") or Path.home() / "job-search")
CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
NEEDS = {"Triage": {"Date found", "Decision", "Company", "Role", "Verdict", "Key", "Order"},
         "Skipped": {"Company", "Role", "Decision", "Key", "Order"},
         "job": {"Company", "Role"},
         "Runs": {"Run id", "Claimed", "State"}}
MAX_AGE = dt.timedelta(minutes=30)
HOLD, RENEW = dt.timedelta(minutes=10), dt.timedelta(minutes=8)
SKEW = dt.timedelta(minutes=2)  # The clocks of two computers can differ by this much


def stop(why):
    sys.exit(f"sheet_check: {why}")


# ---------- the tabs, from the transcript ----------

def transcript(session):
    found = sorted((CLAUDE / "projects").glob(f"*/{session}.jsonl")) if session else []
    return found[0] if found else stop("no transcript for this session")


def blocks(path):
    """Yield (time, block) for each part of each message."""
    for line in path.read_text(errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue  # a line that is still being written
        content = (row.get("message") or {}).get("content")
        if isinstance(content, list) and row.get("timestamp"):
            at = dt.datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
            yield from ((at, b) for b in content if isinstance(b, dict))


def values(block, path):
    """The rows of one get_values result. Claude Code saves a long result in a file of its own."""
    content = block.get("content")
    if isinstance(content, list):
        content = "".join(p.get("text", "") for p in content)
    # The name of that file is the id of the call, or the one that the result gives. Use only its last part.
    named = re.search(r"saved to \S*/tool-results/([\w.-]+\.txt)", content or "")
    saved = path.with_suffix("") / "tool-results" / (named[1] if named else f"{block['tool_use_id']}.txt")
    try:
        return json.loads(saved.read_text() if saved.exists() else content or "").get("values", [])
    except (ValueError, AttributeError):
        return []


def complete(cells, rows, tab):
    """True if the read has the header, the columns this script needs, and room below the last row."""
    last = re.search(r":[A-Z]+(\d+)$", cells)
    return bool(rows) and rows[0] is not None and set(rows[0]) >= NEEDS[tab] and (
        not last or len(rows) < int(last.group(1)))


def read_tabs(path, sheet, tabs, since):
    """{tab: [row as a dict, with its row number]} from the newest complete read of each tab."""
    asked, found = {}, {}
    for at, b in blocks(path):
        if b.get("type") == "tool_use" and b.get("name", "").endswith("get_values"):
            if b["input"].get("spreadsheetId") == sheet:
                asked[b["id"]] = (at, b["input"].get("range", ""))
        elif b.get("type") == "tool_result" and b.get("tool_use_id") in asked:
            at, (tab, _, cells) = asked[b["tool_use_id"]][0], asked[b["tool_use_id"]][1].partition("!")
            tab = tab.strip("'")
            if tab in tabs and cells.startswith("A1:") and at >= since:
                rows = values(b, path)
                if complete(cells, rows, tab):
                    found[tab] = rows
    missing = [t for t in tabs if t not in found]
    if missing:
        stop(f"no complete read of {', '.join(missing)} since {since:%H:%M:%S} UTC. Read each tab from A1, with "
             "all its columns and more rows than it has, then run this again")
    return {tab: [{"row": n, **dict(zip(rows[0], r))} for n, r in enumerate(rows[1:], 2) if any(r)]
            for tab, rows in found.items()}


# ---------- seen ----------

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def key(row):
    """The Key cell. Without one: company|role, if the row has both."""
    names = [slug(row.get(c, "")) for c in ("Company", "Role")]
    return row.get("Key") or ("|".join(names) if all(names) else None)


def day(s):
    for form in ("%m/%d/%Y", "%d-%b-%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, form).date()
        except ValueError:
            continue
    return None


def seen(tabs, now, out):
    keys = sorted({key(r) for rows in tabs.values() for r in rows} - {None})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"keys": keys}, indent=0))
    print(f"wrote {len(keys)} keys to {out}:", ", ".join(f"{t} {len(r)} rows" for t, r in tabs.items()))
    for tab in ("Triage", "Skipped"):
        for r in tabs[tab]:
            if r.get("Decision") == "Apply":
                print(f"QUEUE {tab} row {r['row']}: {r['Company']}, {r['Role']}")
        if any(not r.get("Order") for r in tabs[tab]):
            print(f"NO ORDER {tab} rows", *[r["row"] for r in tabs[tab] if not r.get("Order")])
    today = [r.get("Verdict") for r in tabs["Triage"] if day(r.get("Date found", "")) == now.date()]
    print(f"today: Apply {today.count('Apply')}, Stretch {today.count('Stretch')}")


# ---------- lock ----------

def lock(runs, run_id, now):
    """The holder is the topmost open row that is less than 10 minutes old.

    A time in the future is wrong, and it would keep the lock until that time comes. Such a row never holds the
    lock. That is safe, because its own run gets CLAIM AGAIN here and does not write.
    """
    claims = []
    for r in runs:
        if r.get("State") == "open":
            try:
                claims.append((r["Run id"], now - dt.datetime.fromisoformat(r["Claimed"])))
            except (KeyError, TypeError, ValueError):
                stop(f"Runs row {r['row']} is open, but its Claimed time is not valid. Ask the user")
    mine = dict(claims).get(run_id)
    if mine is None:
        stop(f"no open row for {run_id} in the newest read of Runs. Read Runs!A1:F5000 again")
    if mine < -SKEW:
        return f"CLAIM AGAIN: your claim is in the future. Now is {now:%Y-%m-%dT%H:%M:%S}"
    if mine >= RENEW:
        return f"CLAIM AGAIN: your claim is {mine.seconds // 60} minutes old"
    holder = next(i for i, age in claims if -SKEW <= age < HOLD)
    if holder != run_id:
        return f"WAIT: {holder} has the lock"
    return f"HOLD: your turn. Now is {now:%Y-%m-%dT%H:%M:%S}"


def parse_args(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["seen", "lock"])
    ap.add_argument("--sheet", required=True, help="id of the Application Tracker")
    ap.add_argument("--timezone", required=True, type=ZoneInfo)
    ap.add_argument("--since", type=dt.datetime.fromisoformat, help="ignore the reads before this local time")
    ap.add_argument("--run-id")
    ap.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"))
    ap.add_argument("--out", type=Path, default=HOME / "triage" / "state" / "seen.json")
    a = ap.parse_args(argv)
    if a.command == "lock" and not a.run_id:
        ap.error("lock needs --run-id")
    return a


def main(argv=None, now=None):
    a = parse_args(argv)
    now = now or dt.datetime.now(a.timezone)
    since = a.since.replace(tzinfo=a.timezone) if a.since else now - MAX_AGE
    since = since.astimezone(dt.timezone.utc)
    if a.command == "seen":
        seen(read_tabs(transcript(a.session), a.sheet, ("Triage", "Skipped", "job"), since), now, a.out)
    else:
        runs = read_tabs(transcript(a.session), a.sheet, ("Runs",), since)["Runs"]
        print(lock(runs, a.run_id, now.replace(tzinfo=None)))


if __name__ == "__main__":
    main()
