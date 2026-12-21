#!/usr/bin/env python3
"""Summarise Claude Code token use from local transcripts as one JSON object.

Run:  python3 -I cost_report.py --days 7 [--end YYYY-MM-DD] [--cache DIR] [--rescan]
Standard library only. Reads ~/.claude/projects; writes only its own cache file.
"""
import argparse
import collections
import datetime as dt
import glob
import itertools
import json
import os
import re
import sys
import tempfile
import time

# Bump whenever parse_file's output changes, or old cache entries show stale data.
PARSER_VERSION = 4

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
SKILL_TURNS = 5          # a skill the model loads mid-task counts for this many calls
SHORT_GAP = 300          # the 5-minute rule
TTL_SECONDS = {"5m": 300, "1h": 3600}
NO_TOOL = "(no tool, text only)"
CHARS_PER_TOKEN = 4      # rough, used only for file-read sizes in tips

# One call, as a list, to keep the cache small.
(ID, TS, MODEL, FRESH, OUT, W5, W1, READ, TOOLS, SKILL, CWD, OWNER, GAP, TTL,
 COMPACTED) = range(15)

SKILL_DIR = re.compile(r"^Base directory for this skill: (.+?)\s*$", re.M)
SKILL_PATH = re.compile(r"\.claude/skills/([\w.-]+)/")
CONNECTOR = re.compile(r'## ([0-9a-f]{8}-[0-9a-f-]{27})\\nThis connector is named \\"([^"\\]+)')
PR_REF = re.compile(r"github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)|\b(?:PR|pull request)\s*#?(\d+)", re.I)
SHELL_QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", re.S)
SHELL_SPLIT = re.compile(r"\n|&&|\|\||;|\|")
SHELL_SKIP = {"cd", "mkdir", "set", "break", "export", "source", ".", "true", "sleep", "[", "[[", "test", "fi", "done",
              "esac", "else", "shopt", "unset", "wait", "exit", "for", "case", "function"}
SHELL_LEAD = {"sudo", "time", "env", "nohup", "command", "exec", "timeout", "do", "then", "if", "while", "until",
              "!", "{", "("}
HAS_SUBCOMMAND = {"git": 1, "gh": 2, "npm": 1, "pnpm": 1, "yarn": 1, "npx": 1, "brew": 1, "claude": 2,
                  "docker": 1, "pip": 1, "pip3": 1, "uv": 1, "poetry": 1}
INJECTED = re.compile(r"^\s*(<system-reminder>.*?</system-reminder>|<artifact-content-authored-by-others/>)", re.S)


def epoch(stamp):
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if b.get("type") == "text")


def has_tool_result(content):
    return isinstance(content, list) and any(b.get("type") == "tool_result" for b in content)


def is_real_prompt(row, text):
    """A prompt the person typed. Looks past reminders the app puts in front of it."""
    if row.get("isMeta") or row.get("isSidechain") or row.get("isCompactSummary"):
        return False
    while True:
        rest = INJECTED.sub("", text, count=1)
        if rest == text:
            break
        text = rest
    text = text.strip()
    if text.startswith("<pasted_content"):
        return True
    return bool(text) and not text.startswith("<")


def command_label(command):
    """What a Bash call mainly ran, such as "git commit": its first command that is not
    setup. Only this label is kept, never the command itself."""
    fallback = None
    command = SHELL_QUOTED.sub("_", command.replace("\\\n", " "))   # text in quotes is not a command
    for part in SHELL_SPLIT.split(command):
        words = part.strip().lstrip("({").split()
        while words and (words[0] in SHELL_LEAD or re.match(r"^(\w+=[^\s`(]*|\d+)$", words[0])):
            words.pop(0)
        if not words or words[0].startswith("#"):
            continue
        name = os.path.basename(words[0].strip("\"'"))
        if not re.match(r"^[A-Za-z][\w.+-]*$", name):
            continue
        if name in SHELL_SKIP or name in ("echo", "printf"):
            fallback = fallback or name
            continue
        label, rest = [re.sub(r"^python3?[\d.]*$", "python", name)], words[1:]
        while rest and len(label) <= HAS_SUBCOMMAND.get(name, 0):
            word = rest.pop(0)
            if word in ("-C", "-c") and rest:
                rest.pop(0)
            elif re.match(r"^[a-z][a-z-]*$", word):
                label.append(word)
            elif not word.startswith("-"):
                break
        return " ".join(label)
    return fallback or "other"


def review_of(prompt):
    """The PR a subagent was asked to review, as [repo or None, number]."""
    found = PR_REF.search(prompt)
    if not found or not re.search(r"\breview", prompt, re.I):
        return None
    return [found.group(1), int(found.group(2) or found.group(3))]


def usage_of(usage):
    made = usage.get("cache_creation") or {}
    w5 = made.get("ephemeral_5m_input_tokens") or 0
    w1 = made.get("ephemeral_1h_input_tokens") or 0
    total = usage.get("cache_creation_input_tokens") or 0
    if w5 + w1 != total:      # the total is the billed field; the split is detail
        w1 = min(w1, total)
        w5 = total - w1
    return [usage.get("input_tokens") or 0, usage.get("output_tokens") or 0,
            w5, w1, usage.get("cache_read_input_tokens") or 0]


class Transcript:
    """Reads one transcript, line by line."""

    def __init__(self, path):
        self.is_sub = "/subagents/" in path
        self.calls, self.by_id, self.cwds = [], {}, []
        self.reads, self.read_ids, self.limits = [], {}, []
        self.title, self.connectors, self.review = None, {}, None
        self.base_skill, self.loaded_skill, self.loaded_left = None, None, 0
        self.first_user = True
        self.prev_ts, self.prev_ttl, self.compacted = None, None, False

    def feed(self, line):
        if "This connector is named" in line:
            self.connectors.update(CONNECTOR.findall(line))
        try:
            row = json.loads(line)
        except ValueError:
            return      # the last line of a live session can be half written
        kind = row.get("type")
        if kind == "custom-title":
            self.title = row.get("customTitle") or self.title
        elif kind == "system" and row.get("subtype") == "compact_boundary":
            self.compacted = True
        elif kind == "user":
            self.user(row)
        elif kind == "assistant":
            self.assistant(row)

    def user(self, row):
        content = (row.get("message") or {}).get("content")
        if has_tool_result(content):
            self.tool_results(content)
            return
        text = text_of(content)
        if self.is_sub and self.first_user:
            named = SKILL_PATH.search(text)
            self.base_skill = named.group(1) if named else None
            self.review = review_of(text)
        self.first_user = False
        skill = SKILL_DIR.search(text[:2000]) if row.get("isMeta") else None
        if skill:
            name = os.path.basename(skill.group(1).rstrip("/"))
            if row.get("sourceToolUseID"):   # the model loaded it
                self.loaded_skill, self.loaded_left = name, SKILL_TURNS
            else:                            # a typed /command
                self.base_skill, self.loaded_skill, self.loaded_left = name, None, 0
        elif is_real_prompt(row, text):
            self.base_skill, self.loaded_skill, self.loaded_left = None, None, 0

    def tool_results(self, content):
        for block in content:
            want = self.read_ids.pop(block.get("tool_use_id"), None)
            if want:
                size = len(text_of(block.get("content")))
                self.reads.append([want[0], want[1], size, len(self.calls), want[2]])

    def assistant(self, row):
        message = row.get("message") or {}
        ts = epoch(row["timestamp"])
        if row.get("error") == "rate_limit":
            self.limits.append([row.get("uuid"), ts, text_of(message.get("content"))[:120]])
        if message.get("model") == "<synthetic>" or not message.get("usage"):
            return
        mid = message.get("id") or row.get("uuid")
        tokens = usage_of(message["usage"])
        call = self.by_id.get(mid)
        if call is None:
            call = self.new_call(mid, ts, message.get("model"), tokens, row)
        elif sum(tokens) > sum(call[FRESH:READ + 1]):
            call[FRESH:READ + 1] = tokens    # a cut-off stream logs zeros on one line
        for block in message.get("content") or []:
            if block.get("type") == "tool_use":
                self.tool_use(call, block, ts)
        self.prev_ts = ts
        if call[W5] or call[W1]:
            self.prev_ttl = "5m" if call[W5] else "1h"

    def new_call(self, mid, ts, model, tokens, row):
        skill = self.loaded_skill if self.loaded_left > 0 else self.base_skill
        self.loaded_left = max(0, self.loaded_left - 1)
        cwd = row.get("cwd") or ""
        if cwd not in self.cwds:
            self.cwds.append(cwd)
        gap = None if self.prev_ts is None else round(ts - self.prev_ts)
        call = [mid, ts, model, *tokens, [], skill, self.cwds.index(cwd), row.get("requestSessionId") or "",
                gap, self.prev_ttl, self.compacted]
        self.compacted = False
        self.by_id[mid] = call
        self.calls.append(call)
        return call

    def tool_use(self, call, block, ts):
        name, args = block.get("name") or "?", block.get("input") or {}
        if name == "Bash":       # the label rides behind a tab; see tool_name
            call[TOOLS].append("Bash\t" + command_label(str(args.get("command") or "")))
            return
        call[TOOLS].append(name)
        if name == "Read" and args.get("file_path"):
            part = f"{args.get('offset')}:{args.get('limit')}:{args.get('pages')}"
            self.read_ids[block.get("id")] = [ts, args["file_path"], part]

    def data(self):
        return {"calls": self.calls, "cwds": self.cwds, "reads": self.reads, "limits": self.limits,
                "title": self.title, "connectors": self.connectors, "review": self.review}


def parse_file(path):
    transcript = Transcript(path)
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            transcript.feed(line)
    return transcript.data()


def load_all(root, cache_dir, rescan):
    cache_path = os.path.join(cache_dir, "spend-cache.json")
    old = {}
    if not rescan:
        try:
            with open(cache_path, encoding="utf-8") as handle:
                saved = json.load(handle)
            if saved.get("version") == PARSER_VERSION and saved.get("root") == root:
                old = saved["files"]
        except (OSError, ValueError, KeyError):
            pass
    files, parsed, failed = {}, 0, []
    for path in sorted(glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True)):
        try:
            stat = os.stat(path)
            hit = old.get(path)
            if hit and hit["mtime"] == stat.st_mtime_ns and hit["size"] == stat.st_size:
                files[path] = hit
                continue
            entry = {"mtime": stat.st_mtime_ns, "size": stat.st_size,
                     "born": getattr(stat, "st_birthtime", stat.st_mtime), "data": parse_file(path)}
            files[path] = entry
            parsed += 1
        except (OSError, KeyError, TypeError, ValueError, AttributeError) as error:
            failed.append(f"{os.path.basename(path)}: {type(error).__name__}")
    if parsed or set(files) != set(old):
        os.makedirs(cache_dir, mode=0o700, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=cache_dir)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"version": PARSER_VERSION, "root": root, "files": files}, handle)
        os.replace(temp, cache_path)
    return files, parsed, failed


def session_of(root, path):
    parts = os.path.relpath(path, root).split(os.sep)
    return parts[1][:-6] if len(parts) == 2 else parts[1]


def unique_calls(root, files):
    """Each API call once. A forked session copies its parent's lines, so the same
    message sits in several files: it belongs to the session that made the request."""
    best = {}
    for path, entry in files.items():
        session = session_of(root, path)
        for index, call in enumerate(entry["data"]["calls"]):
            is_owner = not call[OWNER] or call[OWNER] == session
            rank = (not is_owner, entry["born"], path)
            if call[ID] not in best or rank < best[call[ID]][0]:
                best[call[ID]] = (rank, path, session, index, call)
    return [(path, session, index, call) for _, path, session, index, call in best.values()]


def tokens_of(call):
    return call[FRESH] + call[OUT] + call[W5] + call[W1] + call[READ]


def context_of(call):
    return call[FRESH] + call[W5] + call[W1] + call[READ]


def price_of(prices, call):
    price = prices.get(call[MODEL]) or prices.get(re.sub(r"-\d{8}$", "", call[MODEL]))
    if price and "above" in price and context_of(call) > price["above_prompt_tokens"]:
        return price["above"]
    return price


def dollars(price, call):
    return (call[FRESH] * price["input"] + call[OUT] * price["output"] + call[W5] * price["write_5m"]
            + call[W1] * price["write_1h"] + call[READ] * price["read"]) / 1e6


class Table:
    def __init__(self):
        self.rows = {}

    def add(self, key, tokens, usd, calls=1, **extra):
        row = self.rows.setdefault(key, {"name": key, "tokens": 0, "usd": 0.0, "calls": 0, "unpriced": False})
        row["tokens"] += tokens
        row["calls"] += calls
        if usd is None:
            row["unpriced"] = True
        else:
            row["usd"] += usd
        row.update(extra)

    def done(self, total, top=None):
        rows = sorted(self.rows.values(), key=lambda r: -r["tokens"])
        for row in rows:
            row["share"] = row["tokens"] / total if total else 0
            row["tokens"] = round(row["tokens"])
            row["usd"] = round(row["usd"], 4)
        return rows[:top] if top else rows


def tool_name(name, connectors):
    """mcp__server__tool becomes "MCP: server", with a connector's id shown as its name."""
    if not name.startswith("mcp__"):
        return name.split("\t")[0]
    server = name.split("__")[1]
    return "MCP: " + connectors.get(server, server)


NO_PROJECT = ("/", HOME, "")


def project_root(cwd):
    """The repository a folder is in, or the folder itself."""
    path = cwd.split("/.claude/worktrees/")[0]
    if "/scratch-workspaces/" in path:
        return "(no folder)"
    probe = path
    while probe not in NO_PROJECT and not os.path.exists(os.path.join(probe, ".git")):
        probe = os.path.dirname(probe)
    return path if probe in NO_PROJECT else probe


def project_names(files):
    """Map each folder a session worked in to a project name."""
    roots = {cwd: project_root(cwd) for e in files.values() for cwd in e["data"]["cwds"]}
    # Without a repo, a subfolder belongs to the highest folder also worked in.
    known = {r for r in roots.values() if r not in (*NO_PROJECT, "(no folder)")}
    for cwd, root in roots.items():
        roots[cwd] = min((k for k in known if root.startswith(k + "/")), key=len, default=root)
    names = collections.defaultdict(set)
    for root in roots.values():
        names[os.path.basename(root) or root].add(root)

    def label(root):
        name = os.path.basename(root) or root
        return name if len(names[name]) == 1 else f"{name} ({os.path.basename(os.path.dirname(root))})"

    return {cwd: label(root) for cwd, root in roots.items()}


def repeats(data):
    """Each file part that was read again in the same context, as (name, size, call index)."""
    calls, seen, reset = data["calls"], set(), 0
    for _, name, size, at, part in data["reads"]:
        if any(call[COMPACTED] for call in calls[reset:at]):
            seen.clear()
        reset = at
        if (name, part) in seen:
            yield name, size, at
        seen.add((name, part))


def repeat_reads(files, picked, prices):
    """Estimate what reading the same part of a file twice in one context cost: the
    text goes in again, then is re-read on each later call until the next compaction."""
    in_range = {(path, index) for path, _, index, _, _ in picked}
    tokens = usd = count = 0
    names = collections.Counter()
    for path, entry in files.items():
        calls = entry["data"]["calls"]
        for name, size, at in repeats(entry["data"]):
            later = itertools.takewhile(lambda n: not calls[n][COMPACTED], range(at, len(calls)))  # noqa: B023
            carried = [price_of(prices, calls[n]) for n in later if (path, n) in in_range]
            extra = size / CHARS_PER_TOKEN
            tokens += extra * len(carried)
            usd += sum(extra * price["read"] / 1e6 for price in carried if price)
            if carried:
                count += 1
                names[os.path.basename(name)] += 1
    return {"tokens": round(tokens), "usd": usd, "count": count, "top": names.most_common(1)}


def limit_hits(files, first, end):
    hits = {}
    for entry in files.values():
        for uid, ts, text in entry["data"]["limits"]:
            if first <= dt.date.fromtimestamp(ts) <= end:
                hits[uid] = {"at": dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M"), "text": text}
    return sorted(hits.values(), key=lambda h: h["at"])


def busiest_window(picked):
    calls = sorted((call[TS], tokens_of(call)) for _, _, _, call, _ in picked)
    best, start, running = (0, None), 0, 0
    for ts, tokens in calls:
        running += tokens
        while calls[start][0] <= ts - 5 * 3600:
            running -= calls[start][1]
            start += 1
        if running > best[0]:
            best = (running, calls[start][0])
    return {"tokens": best[0],
            "from": dt.datetime.fromtimestamp(best[1]).strftime("%Y-%m-%d %H:%M") if best[1] else None}


def tips(summary, rereads, start_size):
    over_200k, over_100k, cold = summary.over_200k, summary.over_100k, summary.cold
    often = f" (most often {rereads['top'][0][0]})" if rereads["top"] else ""
    rows = [
        {"title": "Start a fresh session instead of carrying on past 200k tokens",
         "why": "Context above 200k was re-read on every call.",
         "tokens": over_200k[0], "usd": over_200k[1]},
        {"title": "Compact earlier, at about 100k tokens",
         "why": "This is the part of each call between 100k and 200k.",
         "tokens": over_100k[0], "usd": over_100k[1]},
        {"title": "Finish or restart before a long break",
         "why": f"{cold['calls']} calls came back after the cache expired and wrote the context again.",
         "tokens": cold["tokens"], "usd": cold["usd"]},
        {"title": "Trim what loads at the start: CLAUDE.md, skills, MCP tools",
         "why": f"A typical session starts at about {round(start_size / 1000)}k tokens. "
                "This is the saving from cutting 10k.",
         "tokens": 10000 * summary.main_calls, "usd": 10000 * summary.main_read_usd},
        {"title": "Stop re-reading the same file",
         "why": f"{rereads['count']} repeat reads, then carried in context{often}.",
         "tokens": rereads["tokens"], "usd": rereads["usd"]},
    ]
    rows = [dict(r, tokens=round(r["tokens"]), usd=round(r["usd"], 4)) for r in rows if r["tokens"] > 0]
    rows.sort(key=lambda r: -r["usd"])
    return [r for n, r in enumerate(rows) if n < 3 or r["tokens"] > summary.total / 1000]


def chart(day_rows):
    """Bars for the pane: one per day, or one per 7 days when the range is long."""
    if len(day_rows) <= 31:
        return {"unit": "day", "rows": [{"name": r["name"], "tokens": r["tokens"]} for r in day_rows]}
    size = 7 if len(day_rows) <= 217 else 30
    rows = []
    for at in range(len(day_rows) % size - size if len(day_rows) % size else 0, len(day_rows), size):
        group = day_rows[max(0, at):at + size]
        rows.append({"name": group[0]["name"], "tokens": sum(r["tokens"] for r in group)})
    return {"unit": f"{size} days", "rows": rows}


class Summary:
    """Running totals over the calls in range."""

    def __init__(self, first, days):
        self.by_day, self.by_model, self.by_session = Table(), Table(), Table()
        self.by_project, self.by_tool, self.by_skill = Table(), Table(), Table()
        for n in range(days):
            self.by_day.add((first + dt.timedelta(days=n)).isoformat(), 0, 0, calls=0)
        self.kinds, self.unpriced = collections.Counter(), collections.Counter()
        self.total, self.usd = 0, 0.0
        self.sub = {"tokens": 0, "usd": 0.0, "calls": 0, "agents": set()}
        self.cold = {"tokens": 0, "usd": 0.0, "calls": 0, "tokens_5min_rule": 0, "calls_5min_rule": 0}
        self.over_200k, self.over_100k = [0, 0.0], [0, 0.0]
        self.main_calls, self.main_read_usd = 0, 0.0

    def add(self, path, session, call, day, price, project, connectors):
        tokens, usd = tokens_of(call), dollars(price, call) if price else None
        self.total += tokens
        self.usd += usd or 0
        if not price:
            self.unpriced[call[MODEL]] += tokens
        self.kinds.update(cache_read=call[READ], cache_write=call[W5] + call[W1], output=call[OUT],
                          fresh_input=call[FRESH])
        self.by_day.add(day, tokens, usd)
        self.by_model.add(call[MODEL], tokens, usd)
        self.by_project.add(project, tokens, usd)
        self.by_session.add(session, tokens, usd)
        self.by_skill.add(call[SKILL] or "(no skill)", tokens, usd)
        tools = call[TOOLS] or [NO_TOOL]
        for tool in tools:      # an even split: the log has no per-tool token count
            self.by_tool.add(tool_name(tool, connectors), tokens / len(tools),
                             None if usd is None else usd / len(tools), calls=1 / len(tools))
        self.add_cold(call, price)
        if "/subagents/" in path:
            self.sub["tokens"] += tokens
            self.sub["usd"] += usd or 0
            self.sub["calls"] += 1
            self.sub["agents"].add(path)
        else:
            self.add_context(call, price["read"] / 1e6 if price else 0)

    def add_cold(self, call, price):
        """Count what a call wrote again because the cache had expired."""
        written = call[W5] + call[W1]
        if call[GAP] is None or not written:
            return
        if call[GAP] > SHORT_GAP:
            self.cold["tokens_5min_rule"] += written
            self.cold["calls_5min_rule"] += 1
        if call[TTL] and call[GAP] > TTL_SECONDS[call[TTL]]:
            self.cold["tokens"] += written
            self.cold["calls"] += 1
            if price:
                self.cold["usd"] += (call[W5] * price["write_5m"] + call[W1] * price["write_1h"]
                                     - written * price["read"]) / 1e6

    def add_context(self, call, read_price):
        """Count the re-read context above 100k and 200k tokens in the main session."""
        context = context_of(call)
        self.main_calls += 1
        self.main_read_usd += read_price
        high = min(max(0, context - 200000), call[READ])
        mid = min(max(0, min(context, 200000) - 100000), call[READ] - high)
        for band, tokens in ((self.over_200k, high), (self.over_100k, mid)):
            band[0] += tokens
            band[1] += tokens * read_price

    def sections(self, titles):
        total, writes = self.total, self.kinds["cache_write"]
        sessions = self.by_session.done(total, 10)
        for row in sessions:
            row["id"] = row["name"]
            row["name"] = titles.get(row["id"]) or "untitled " + row["id"][:8]
        cold, sub = self.cold, self.sub
        return {
            "by_type": {k: self.kinds[k] for k in ("cache_read", "cache_write", "output", "fresh_input")},
            "by_day": sorted(self.by_day.done(total), key=lambda r: r["name"]),
            "by_model": self.by_model.done(total),
            "by_project": self.by_project.done(total),
            "by_session": sessions,
            "by_tool": self.by_tool.done(total),
            "by_skill": self.by_skill.done(total),
            "subagents": {"tokens": sub["tokens"], "usd": round(sub["usd"], 4), "calls": sub["calls"],
                          "agents": len(sub["agents"]), "share": share(sub["tokens"], total)},
            "cold": dict(cold, usd=round(cold["usd"], 4), share=share(cold["tokens"], writes),
                         share_5min_rule=share(cold["tokens_5min_rule"], writes)),
        }


def share(part, whole):
    return part / whole if whole else 0


def main_transcripts(root, files):
    """(session, data) for each transcript that is not a subagent's."""
    return [(session_of(root, path), entry["data"]) for path, entry in files.items() if "/subagents/" not in path]


def typical_start(root, files, sessions):
    """What a session holds before any work: the median context of the first call."""
    starts = sorted(context_of(data["calls"][0]) for session, data in main_transcripts(root, files)
                    if data["calls"] and session in sessions and data["calls"][0][OWNER] in ("", session))
    return starts[len(starts) // 2] if starts else 0


def session_titles(root, files):
    return {session: data["title"] for session, data in main_transcripts(root, files) if data["title"]}


def all_connectors(files):
    return {key: name for entry in files.values() for key, name in entry["data"]["connectors"].items()}


def load_prices():
    with open(os.path.join(HERE, "prices.json"), encoding="utf-8") as handle:
        return json.load(handle)


def check_sums(report):
    """Each table must add up to the total. Rounding shared tool turns can move a row by 1."""
    total, faults = report["totals"]["tokens"], []
    for name in ("by_day", "by_model", "by_project", "by_tool", "by_skill"):
        drift = abs(sum(r["tokens"] for r in report[name]) - total)
        if drift > len(report[name]):
            faults.append(f"{name} does not add up (off by {drift})")
    if sum(report["by_type"].values()) != total:
        faults.append("by_type does not add up")
    return faults


def parse_args(argv=None):
    args = argparse.ArgumentParser()
    args.add_argument("--days", type=int, default=7)
    args.add_argument("--end", help="last local day to include, YYYY-MM-DD (default today)")
    args.add_argument("--root", default=os.path.join(HOME, ".claude", "projects"))
    args.add_argument("--cache", default=os.path.join(HOME, ".cache", "claude-spend"))
    args.add_argument("--rescan", action="store_true")
    opt = args.parse_args(argv)
    opt.days = max(1, min(opt.days, 3650))
    opt.last = dt.date.fromisoformat(opt.end) if opt.end else dt.date.today()
    opt.first = opt.last - dt.timedelta(days=opt.days - 1)
    return opt


def make_report(opt, files, parsed, failed, started):
    price_file = load_prices()
    prices, projects, connectors = price_file["models"], project_names(files), all_connectors(files)
    picked, summary = [], Summary(opt.first, opt.days)
    for path, session, index, call in unique_calls(opt.root, files):
        day = dt.date.fromtimestamp(call[TS])
        if opt.first <= day <= opt.last:
            picked.append((path, session, index, call, day.isoformat()))
            project = projects[files[path]["data"]["cwds"][call[CWD]]]
            summary.add(path, session, call, day.isoformat(), price_of(prices, call), project, connectors)
    sessions = summary.by_session.rows
    report = {
        "range": {"days": opt.days, "first": opt.first.isoformat(), "last": opt.last.isoformat()},
        "totals": {"tokens": summary.total, "sessions": len(sessions), "calls": len(picked),
                   "usd": round(summary.usd, 4), "unpriced": dict(summary.unpriced)},
        **summary.sections(session_titles(opt.root, files)),
        "limits": limit_hits(files, opt.first, opt.last),
        "busiest_5h": busiest_window(picked),
        "tips": tips(summary, repeat_reads(files, picked, prices), typical_start(opt.root, files, sessions)),
        "prices": {"checked": price_file["checked"], "source": price_file["source"]},
        "scan": {"files": len(files), "parsed": parsed, "failed": list(failed),
                 "seconds": round(time.time() - started, 2), "at": dt.datetime.now().strftime("%H:%M")},
    }
    report["chart"] = chart(report["by_day"])
    report["scan"]["failed"] += check_sums(report)
    return report


def main(argv=None):
    opt, started = parse_args(argv), time.time()
    json.dump(make_report(opt, *load_all(opt.root, opt.cache, opt.rescan), started), sys.stdout)


if __name__ == "__main__":
    main()
