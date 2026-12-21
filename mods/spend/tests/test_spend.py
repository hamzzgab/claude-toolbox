"""Tests for the /spend scripts, on small transcripts made here."""
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

import pytest

import cost_report as core
import view_data

BASE = dt.datetime.now().astimezone().replace(hour=1, minute=0, second=0, microsecond=0)
PARENT, FORK = "aaaa", "bbbb"


def at(minutes):
    return (BASE + dt.timedelta(minutes=minutes)).isoformat()


def user(text, **more):
    return {"type": "user", "message": {"content": text}, **more}


def call(mid, minute, read=100, write=10, model="claude-opus-5-5", tools=(), ttl="1h", **more):
    split = {f"ephemeral_{t}_input_tokens": write if ttl == t else 0 for t in ("5m", "1h")}
    return {"type": "assistant", "timestamp": at(minute), "cwd": "/nowhere/app", "uuid": mid, "message": {
        "id": mid, "model": model, "content": [{"type": "tool_use", "name": t, "id": mid + t} for t in tools],
        "usage": {"input_tokens": 1, "output_tokens": 2, "cache_creation_input_tokens": write,
                  "cache_read_input_tokens": read, "cache_creation": split}}, **more}


def skill(name, **more):
    return user(f"Base directory for this skill: /x/{name}\n\n# hi", isMeta=True, **more)


def read_file(mid, minute, path, body):
    """A call that reads a file, and the result that comes back."""
    row = call(mid, minute, tools=["Read"])
    row["message"]["content"][0]["input"] = {"file_path": path}
    return [row, user([{"type": "tool_result", "tool_use_id": mid + "Read", "content": body}])]


def calls(rows):
    return {r["name"]: r["calls"] for r in rows}


@pytest.fixture
def run(tmp_path, capsys):
    """Write the transcripts, run a script on them, and return its JSON."""
    def go(files, script=core, days=1, *args):
        for name, rows in files.items():
            path = tmp_path / "p" / "proj" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join(json.dumps(r) for r in rows) + '\n{"type":"assis')  # a half-written line
        script.main(["--days", str(days), "--root", str(tmp_path / "p"), "--cache", str(tmp_path / "c"), *args])
        return json.loads(capsys.readouterr().out)
    return go


@pytest.fixture
def busy():
    """A session, a fork of it, and a subagent."""
    parent = [
        user("hello"), call("m1", 0), call("m1", 0, tools=["Bash", "Read"]),                # one message, two lines
        user("<command-name>/apply</command-name>"), skill("apply"), call("m2", 1),
        skill("helper", sourceToolUseID="t"), *[call(f"h{n}", 2) for n in range(7)],        # 5 helper, then apply
        user("<task-notification>x"), call("m3", 3),                                        # not a prompt
        user("<system-reminder>r</system-reminder>\nreal words"), call("m4", 4),            # a prompt: skill ends
        user("<command-name>/apply</command-name>"), skill("apply"), call("m5", 5),
        user("\n<pasted_content id=1>x</pasted_content>"), call("m6", 25),                  # 20 min: cache still warm
        user("<command-name>/model</command-name>"), call("m7", 100, model="mystery-1"),    # 75 min: expired
    ]
    fork = [{**r, "requestSessionId": PARENT} if r["type"] == "assistant" else r for r in parent] + [call("f1", 101)]
    agent = [user("Follow /h/.claude/skills/triage/SKILL.md", isSidechain=True),
             call("s1", 0, ttl="5m"), call("s2", 10, ttl="5m")]                             # 10 min: expired
    return {f"{PARENT}.jsonl": parent, f"{FORK}.jsonl": fork, f"{PARENT}/subagents/agent-1.jsonl": agent}


def test_report_counts_each_call_once(run, busy):
    got = run(busy)
    assert got["totals"]["calls"] == 17 and got["totals"]["tokens"] == 17 * 113
    assert calls(got["by_session"]) == {"untitled aaaa": 16, "untitled bbbb": 1}
    assert calls(got["by_skill"]) == {"(no skill)": 5, "apply": 5, "helper": 5, "triage": 2}
    assert (got["cold"]["calls"], got["cold"]["calls_5min_rule"]) == (2, 3)
    assert got["totals"]["unpriced"] == {"mystery-1": 113}
    assert calls(got["by_tool"])["Bash"] == 0.5
    assert got["subagents"]["calls"] == 2
    assert got["scan"]["failed"] == []


def test_the_cache_gives_the_same_answer(run, busy):
    first, second, forced = run(busy), run({}), run({}, core, 1, "--rescan")
    assert [r["scan"].pop("parsed") for r in (first, second, forced)] == [3, 0, 3]
    for r in (first, second, forced):
        del r["scan"]
    assert first == second == forced


def test_a_broken_cache_or_transcript_does_not_stop_the_report(run, busy, tmp_path):
    (tmp_path / "c").mkdir()
    (tmp_path / "c" / "spend-cache.json").write_text("{broken")
    got = run({**busy, "dddd.jsonl": [{**call("x", 1), "timestamp": None}]})
    assert got["totals"]["calls"] == 17
    assert got["scan"]["failed"] == ["dddd.jsonl: AttributeError"]


def test_no_transcripts(run):
    got = run({})
    assert got["totals"]["tokens"] == 0 and got["tips"] == [] and got["busiest_5h"]["from"] is None


def test_titles_limits_connectors_and_long_ranges(run):
    ident = "12345678-1234-1234-1234-123456789012"
    limited = {**call("l", 3), "error": "rate_limit"}
    limited["message"] = {"model": "<synthetic>", "content": [{"type": "text", "text": "Limit reached"}]}
    tool = call("m", 1, tools=[f"mcp__{ident}__search"])
    note = user(f'## {ident}\nThis connector is named "Notes"')
    got = run({"cccc.jsonl": [{"type": "custom-title", "customTitle": "My work"}, note, tool, limited]}, core, 40)
    assert got["by_session"][0]["name"] == "My work"
    assert [h["text"] for h in got["limits"]] == ["Limit reached"]
    assert calls(got["by_tool"]) == {"MCP: Notes": 1}
    assert got["chart"]["unit"] == "7 days" and sum(r["tokens"] for r in got["chart"]["rows"]) == 113


def test_a_cut_off_stream_keeps_the_larger_count(run):
    assert run({"cccc.jsonl": [call("m", 1, read=0, write=0), call("m", 1)]})["totals"]["tokens"] == 113


def test_repeat_reads_stop_at_a_compaction(run):
    twice = [*read_file("a", 1, "/x/big.md", "x" * 4000), *read_file("b", 2, "/x/big.md", "x" * 4000), call("c", 3)]
    compact = {"type": "system", "subtype": "compact_boundary"}
    after = [compact, call("d", 4), *read_file("e", 5, "/x/big.md", "x" * 4000), call("f", 6)]
    [tip] = [t for t in run({"cccc.jsonl": twice + after})["tips"] if "re-reading" in t["title"]]
    assert tip["why"] == "1 repeat reads, then carried in context (most often big.md)."
    assert tip["tokens"] == 1000


def test_long_context_uses_the_higher_price_and_gives_tips(run):
    price = core.load_prices()["models"]["claude-haiku-5-5"]
    got = run({"cccc.jsonl": [call("m", 1, read=250000, write=0, model="claude-haiku-5-5-20260101")]})
    above = price["above"]
    assert got["totals"]["usd"] == round((above["input"] + 2 * above["output"] + 250000 * above["read"]) / 1e6, 4)
    tokens = {t["title"][:7]: t["tokens"] for t in got["tips"]}
    assert (tokens["Start a"], tokens["Compact"]) == (50001, 100000)


@pytest.mark.parametrize("command,label", [
    ("cd /x && git -C /y commit -m 'a; b'", "git commit"), ("S=/tmp\nset -e\ngh pr view 18 --json x", "gh pr view"),
    ("python3 - <<'EOF'\nimport os\nEOF", "python"), ("FOO=1 npm run build | tail", "npm run"),
    ("for f in *; do cat $f; done", "cat"), ("# note\nls -la", "ls"), ("cd /x", "cd"), ("", "other"),
    ("/opt/homebrew/bin/jq . a", "jq"), ("echo hi; grep x y", "grep"), ("git ./x", "git"), ("$X y", "other"),
    ('echo "Intel; Drill"; timeout 5 curl x', "curl"), ('F="/a b/c.txt"; head $F', "head"),
    ("mkdir -p x && cp a b", "cp")])
def test_only_a_label_of_a_command_is_kept(command, label):
    assert core.command_label(command) == label


@pytest.mark.parametrize("prompt,found", [
    ("Review https://github.com/a/b/pull/23 for bugs", ["a/b", 23]), ("Please review PR #7", [None, 7]),
    ("Summarise PR 7", None), ("Review this file", None)])
def test_review_of(prompt, found):
    assert core.review_of(prompt) == found


def test_project_names(tmp_path):
    repo, one, two = tmp_path / "repo", tmp_path / "x" / "app", tmp_path / "y" / "app"
    for folder in (repo / ".git", repo / "src", one / "deep", two):
        folder.mkdir(parents=True)
    folders = [f"{repo}/src", f"{repo}/.claude/worktrees/w", str(one), f"{one}/deep", str(two), "/a/scratch-workspaces/1"]
    names = core.project_names({"f": {"data": {"cwds": folders}}})
    assert [names[f] for f in folders] == ["repo", "repo", "app (x)", "app (x)", "app (y)", "(no folder)"]


def test_a_table_that_does_not_add_up_is_reported():
    report = {"totals": {"tokens": 100}, "by_type": {"output": 90}}
    report.update({k: [{"tokens": 100}] for k in ("by_day", "by_model", "by_project", "by_tool")}, by_skill=[{"tokens": 9}])
    assert core.check_sums(report) == ["by_skill does not add up (off by 91)", "by_type does not add up"]


def test_cards(run):
    bash = call("b1", 1, tools=["Bash", "Bash"])
    for block, command in zip(bash["message"]["content"], ("git status", "cd /x && ls")):
        block["input"] = {"command": command}
    unknown = call("b2", 2, model="mystery-1", tools=["mcp__box__open"])
    seen = run({"cccc.jsonl": [user("hi"), bash, unknown],
                "cccc/subagents/agent-1.jsonl": [user("Review PR #7", isSidechain=True), call("r1", 2)],
                "cccc/subagents/agent-2.jsonl": [user("Review PR #7 again", isSidechain=True), call("r2", 3)]},
               view_data, 2)
    cards = seen["cards"]
    assert seen["report"]["scan"]["failed"] == []
    tools = {r["name"]: r for r in cards["tool"]["rows"]}
    assert {r["name"]: r["tokens"] for r in tools["Bash"]["subs"]} == {"git status": 56, "ls": 56}
    assert tools["MCP: box"]["unpriced"] and tools["MCP: box"]["usd"] == 0
    [review] = cards["pr"]["rows"]
    assert review["tokens"] == 226 and review["name"].startswith("#7 · 2 agents · ")
    assert cards["session"]["rows"][0]["name"] == "untitled cccc"
    assert sum(r["tokens"] for r in cards["type"]["rows"]) == seen["report"]["totals"]["tokens"]
    assert cards["model"]["rows"][0]["spark"][0] == [0, 0.0]


def test_the_scripts_run_the_way_the_mod_runs_them(tmp_path):
    script = Path(view_data.__file__)
    out = subprocess.run([sys.executable, "-I", str(script), "--days", "1", "--root", str(tmp_path), "--cache",
                          str(tmp_path / "c")], capture_output=True, text=True, check=True).stdout
    assert json.loads(out)["report"]["totals"]["tokens"] == 0
