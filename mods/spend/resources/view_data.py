#!/usr/bin/env python3
"""Shape cost_report.py's numbers for the /spend cards. All parsing stays there.

Run:  python3 -I view_data.py --days 7 [--end YYYY-MM-DD] [--cache DIR] [--rescan]
Prints {"report": <cost_report's own output>, "cards": {...}, "days": [...]}.
"""
import datetime as dt
import importlib.util
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SPARK = 14        # sparkline width: longer ranges share their days out over 14 steps
SUBS = 5

spec = importlib.util.spec_from_file_location("cost_report", os.path.join(HERE, "cost_report.py"))
core = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(core)


def clean(name, row):
    return {"name": name, "tokens": round(row["tokens"]), "usd": round(row["usd"], 4), "unpriced": row["unpriced"]}


def top(rows, count):
    """The names of the largest rows, by tokens. Keeps enough to show the top ones in either unit."""
    by_tokens = sorted(rows, key=lambda n: -rows[n]["tokens"])
    if not count:
        return by_tokens
    wanted = {*by_tokens[:count], *sorted(rows, key=lambda n: -rows[n]["usd"])[:count]}
    return [n for n in by_tokens if n in wanted]


class Card:
    def __init__(self, steps):
        self.steps, self.rows = steps, {}

    def add(self, name, step, tokens, usd, sub=None):
        row = self.rows.setdefault(name, {"tokens": 0, "usd": 0.0, "unpriced": False, "subs": {},
                                          "spark": [[0, 0.0] for _ in range(self.steps)]})
        targets = [row]
        if sub is not None:
            targets.append(row["subs"].setdefault(sub, {"tokens": 0, "usd": 0.0, "unpriced": False}))
        for target in targets:
            target["tokens"] += tokens
            target["usd"] += usd or 0
            target["unpriced"] = target["unpriced"] or usd is None
        row["spark"][step][0] += tokens
        row["spark"][step][1] += usd or 0

    def done(self, label=str, sub_label=str, keep=None):
        out = []
        for name in top(self.rows, keep):
            row, subs = self.rows[name], self.rows[name]["subs"]
            item = dict(clean(label(name), row), id=name)
            if self.steps > 1:
                item["spark"] = [[round(t), round(u, 4)] for t, u in row["spark"]]
            if len(subs) > 1:
                item["subs"] = [clean(sub_label(n), subs[n]) for n in top(subs, SUBS)]
                item["sub_count"] = len(subs)
            out.append(item)
        return {"count": len(self.rows), "rows": out}


def type_costs(call, price):
    """(kind, tokens, dollars or None) for each kind of token in a call."""
    kinds = (("Cache read", (("read", call[core.READ]),)),
             ("Cache write", (("write_5m", call[core.W5]), ("write_1h", call[core.W1]))),
             ("Output", (("output", call[core.OUT]),)),
             ("Fresh input", (("input", call[core.FRESH]),)))
    for name, parts in kinds:
        count = sum(n for _, n in parts)
        if count:
            yield name, count, sum(n * price[key] for key, n in parts) / 1e6 if price else None


class Cards:
    """The /spend cards: one call goes into each of them."""

    def __init__(self, steps):
        self.type, self.model, self.project, self.tool = Card(steps), Card(steps), Card(steps), Card(steps)
        self.skill, self.session, self.pr = Card(steps), Card(steps), Card(steps)
        self.reviews, self.total, self.usd = {}, 0, 0.0

    def add(self, call, step, price, session, project, connectors):
        tokens, usd = core.tokens_of(call), core.dollars(price, call) if price else None
        self.total += tokens
        self.usd += usd or 0
        for name, count, cost in type_costs(call, price):
            self.type.add(name, step, count, cost)
        self.model.add(call[core.MODEL], step, tokens, usd)
        self.project.add(project, step, tokens, usd, session)
        self.skill.add(call[core.SKILL] or "(no skill)", step, tokens, usd, session)
        self.session.add(session, step, tokens, usd)
        tools = call[core.TOOLS] or [core.NO_TOOL]
        for tool in tools:
            detail = tool.split("__", 2)[2] if tool.count("__") >= 2 else None
            if "\t" in tool:
                detail = tool.split("\t")[1]
            self.tool.add(core.tool_name(tool, connectors), step, tokens / len(tools),
                          None if usd is None else usd / len(tools), detail)
        return tokens, usd

    def add_review(self, key, step, tokens, usd, path, day, model):
        self.pr.add(key, step, tokens, usd)
        seen = self.reviews.setdefault(key, {"agents": set(), "day": day, "models": set()})
        seen["agents"].add(path)
        seen["day"] = max(seen["day"], day)
        seen["models"].add(model.replace("claude-", ""))

    def review_label(self, key):
        seen = self.reviews[key]
        count = len(seen["agents"])
        return (f"#{key.rsplit('#', 1)[1]} · {count} agent{'' if count == 1 else 's'} · "
                f"{seen['day'].isoformat()} · {', '.join(sorted(seen['models']))}")

    def done(self, titles):
        def title(session):
            return titles.get(session) or "untitled " + session[:8]

        return {"type": self.type.done(), "model": self.model.done(), "project": self.project.done(sub_label=title),
                "tool": self.tool.done(), "skill": self.skill.done(sub_label=title),
                "session": self.session.done(label=title, keep=6), "pr": self.pr.done(label=self.review_label)}


def make_cards(opt, files):
    prices, steps = core.load_prices()["models"], min(opt.days, SPARK)
    projects, connectors, cards = core.project_names(files), core.all_connectors(files), Cards(steps)
    for path, session, _, call in core.unique_calls(opt.root, files):
        day = dt.date.fromtimestamp(call[core.TS])
        if not opt.first <= day <= opt.last:
            continue
        data, step = files[path]["data"], (day - opt.first).days * steps // opt.days
        project = projects[data["cwds"][call[core.CWD]]]
        tokens, usd = cards.add(call, step, core.price_of(prices, call), session, project, connectors)
        if data["review"]:
            repo, number = data["review"]
            cards.add_review(f"{repo or project}#{number}", step, tokens, usd, path, day, call[core.MODEL])
    return cards


def main(argv=None):
    opt, started = core.parse_args(argv), time.time()
    files, parsed, failed = core.load_all(opt.root, opt.cache, opt.rescan)
    report = core.make_report(opt, files, parsed, failed, started)
    cards = make_cards(opt, files)
    if cards.total != report["totals"]["tokens"] or abs(cards.usd - report["totals"]["usd"]) > 0.001:
        report["scan"]["failed"].append("cards do not match the report; press rescan")
    json.dump({
        "report": {k: report[k] for k in ("range", "totals", "subagents", "cold", "tips", "scan")},
        "days": [{"date": r["name"], "tokens": r["tokens"], "usd": r["usd"]} for r in report["by_day"]],
        "cards": cards.done(core.session_titles(opt.root, files)),
    }, sys.stdout)


if __name__ == "__main__":
    main()
