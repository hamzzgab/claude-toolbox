"""Tests for the exact Sheet checks, on small transcripts made here."""
import datetime as dt
import json
from zoneinfo import ZoneInfo

import pytest

import sheet_check

TZ = "Europe/Paris"
NOW = dt.datetime(2030, 1, 31, 9, 30, tzinfo=ZoneInfo(TZ))
TRIAGE = [["Date found", "Decision", "Company", "Role", "Verdict", "Key", "Order"],
          ["1/31/2030", "Apply", "Acme", "Data Engineer", "Apply", "acme|data-engineer|1", 2],
          ["31-Jan-2030", "", "Bolt", "Engineer", "Stretch", "", 1],
          ["1/30/2030", "", "Cog", "Engineer", "Apply", "cog|engineer|3"],
          ["soon", "", "Dot", "Engineer", "Maybe", "dot|engineer|4", 1]]
SKIPPED = [["Company", "Role", "Decision", "Key", "Order"], ["Eel", "Engineer", "Apply", "eel|engineer|5", 2], []]
JOB = [["Company", "Role", "Status"], ["Fox (UK)", "Engineer II", "Applied"], ["Gnu", "", "Rejected"]]


def read(n, tab, rows, minute=25, cells="A1:N500", sheet="S", content=json.dumps):
    """A get_values call and its result, `minute` minutes after 09:00 in TZ (08:00 UTC)."""
    at = {"timestamp": f"2030-01-31T08:{minute:02}:00.000Z"}
    call = {"type": "tool_use", "id": f"t{n}", "name": "mcp__x__get_values",
            "input": {"spreadsheetId": sheet, "range": f"{tab}!{cells}"}}
    result = {"type": "tool_result", "tool_use_id": f"t{n}", "content": content({"values": rows})}
    return [{**at, "message": {"content": [call]}}, {**at, "message": {"content": [result]}}]


GOOD = [*read(1, "Triage", TRIAGE), *read(2, "Skipped", SKIPPED), *read(3, "'job'", JOB)]


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    """Write the transcript, run the script, and return what it printed."""
    monkeypatch.setattr(sheet_check, "CLAUDE", tmp_path)
    project = tmp_path / "projects" / "p"
    project.mkdir(parents=True)

    def go(rows, *args, command="seen", session="s1", now=NOW):
        lines = [{"message": None}, {"message": {"content": "hi"}}, *rows]
        (project / "s1.jsonl").write_text("\n".join(map(json.dumps, lines)) + '\n{"half')
        sheet_check.main([command, "--sheet", "S", "--timezone", TZ, "--session", session,
                          "--out", str(tmp_path / "state" / "seen.json"), *args], now)
        return capsys.readouterr().out
    return go


def keys(tmp_path):
    return json.loads((tmp_path / "state" / "seen.json").read_text())["keys"]


def test_seen_has_a_key_for_each_row_of_the_three_tabs(run, tmp_path):
    out = run(GOOD)
    assert keys(tmp_path) == ["acme|data-engineer|1", "bolt|engineer", "cog|engineer|3", "dot|engineer|4",
                              "eel|engineer|5", "fox-uk|engineer-ii"]
    assert "Triage 4 rows, Skipped 1 rows, job 2 rows" in out


def test_seen_prints_the_decisions_the_missing_order_and_the_daily_counts(run):
    out = run(GOOD)
    assert "QUEUE Triage row 2: Acme, Data Engineer" in out and "QUEUE Skipped row 2: Eel, Engineer" in out
    assert "NO ORDER Triage rows 4\n" in out and "NO ORDER Skipped" not in out
    assert "today: Apply 1, Stretch 1" in out


@pytest.mark.parametrize("name,notice", [
    ("t2.txt", "<persisted-output>"),
    ("mcp-Sheets-get_values-ab1.txt", "Error: result (102,791 characters) exceeds maximum allowed tokens. Output has "
     "been saved to /root/.claude/projects/p/s1/tool-results/mcp-Sheets-get_values-ab1.txt. Format: JSON")])
def test_a_long_result_comes_from_its_own_file(run, tmp_path, name, notice):
    saved = tmp_path / "projects" / "p" / "s1" / "tool-results" / name
    saved.parent.mkdir(parents=True)
    saved.write_text(json.dumps({"values": SKIPPED}))
    run([*GOOD[:2], *read(2, "Skipped", [], content=lambda v: notice), *GOOD[4:]])
    assert "eel|engineer|5" in keys(tmp_path)


def test_a_result_can_be_a_list_of_text_parts(run, tmp_path):
    run([*GOOD[:4], *read(3, "job", JOB, content=lambda v: [{"type": "text", "text": json.dumps(v)}])])
    assert "fox-uk|engineer-ii" in keys(tmp_path)


@pytest.mark.parametrize("bad", [
    read(3, "job", JOB, minute=0, cells="A1:G300")[:1],               # no result yet
    read(3, "job", JOB, cells="A1:G3"),                               # full, so it can be cut off
    read(3, "job", JOB, cells="A2:G300"),                             # not from the header
    read(3, "job", [["Company"], ["Fox"]]),                           # a column is missing
    read(3, "job", JOB, sheet="other"),
    read(3, "job", JOB, content=lambda v: "Error: no access"),
    read(3, "job", JOB, content=lambda v: "[1]"),
], ids=["no result", "cut off", "no header", "no column", "other sheet", "error", "not an object"])
def test_an_incomplete_read_stops_the_script_and_writes_nothing(run, tmp_path, bad):
    with pytest.raises(SystemExit, match="no complete read of job"):
        run([*GOOD[:4], *bad])
    assert not (tmp_path / "state").exists()


def test_a_small_read_after_the_full_one_does_not_replace_it(run, tmp_path):
    run([*GOOD, *read(9, "Triage", TRIAGE[:2], minute=26, cells="A1:N2")])
    assert "cog|engineer|3" in keys(tmp_path)


def test_old_reads_do_not_count(run):
    with pytest.raises(SystemExit, match="no complete read of Triage, Skipped, job"):
        run(GOOD, now=NOW + dt.timedelta(hours=1))
    with pytest.raises(SystemExit, match="no complete read"):
        run(GOOD, "--since", "2030-01-31T09:26:00")
    assert run(GOOD, "--since", "2030-01-31T09:25:00")


def test_no_transcript(run):
    for session in ("s2", ""):
        with pytest.raises(SystemExit, match="no transcript"):
            run(GOOD, session=session)


def runs(*claims):
    rows = [["Run id", "Runner", "Claimed", "State"], *[[i, "x", c, s] for i, c, s in claims]]
    return read(1, "Runs", rows, cells="A1:F5000")


@pytest.mark.parametrize("claims,answer", [
    ([("a", "2030-01-31T09:29:00", "done"), ("me", "2030-01-31T09:29:30", "open")], "HOLD: your turn. Now is 2030-01-31T09:30:00"),
    ([("a", "2030-01-31T09:20:01", "open"), ("me", "2030-01-31T09:29:30", "open")], "WAIT: a has the lock"),
    ([("a", "2030-01-31T09:20:00", "open"), ("me", "2030-01-31T09:29:30", "open")], "HOLD"),  # a is 10 minutes old
    ([("me", "2030-01-31T09:29:30", "open"), ("b", "2030-01-31T09:29:00", "open")], "HOLD"),  # the top row wins
    ([("me", "2030-01-31T09:22:00", "open")], "CLAIM AGAIN: your claim is 8 minutes old"),
    ([("a", "2030-01-31T11:00:00", "open"), ("me", "2030-01-31T09:29:30", "open")], "HOLD"),  # a cannot be right
    ([("a", "2030-01-31T09:31:30", "open"), ("me", "2030-01-31T09:29:30", "open")], "WAIT"),  # its clock is ahead
    ([("me", "2030-01-31T11:00:00", "open")], "CLAIM AGAIN: your claim is in the future"),
])
def test_lock(run, claims, answer):
    assert run(runs(*claims), "--run-id", "me", command="lock").startswith(answer)


def test_lock_stops_when_it_cannot_judge(run):
    with pytest.raises(SystemExit, match="no open row for me"):
        run(runs(("me", "2030-01-31T09:29:00", "done")), "--run-id", "me", command="lock")
    with pytest.raises(SystemExit, match="row 2 is open"):
        run(runs(("a", "today", "open")), "--run-id", "me", command="lock")
    with pytest.raises(SystemExit, match="row 2 is open"):
        run(runs(("a", "2030-01-31T09:29:00Z", "open")), "--run-id", "me", command="lock")
    with pytest.raises(SystemExit):
        run(runs(), command="lock")
