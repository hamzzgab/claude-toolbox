#!/usr/bin/env python3
"""Fetch new job ads from the boards in sources.json.

Does the mechanical part of the daily triage: fetch every board in parallel,
keep ads in your target locations (location_keep) that pass the title filter and were posted recently,
drop ads already seen, and write one JSON file of candidates with their
description text. Claude then only gates and scores what is in that file.

Usage:
  python3 fetch_jobs.py [--days 3] [--seen seen.json] [--out candidates.json] [--limit 40]

--seen is a JSON file written by the triage run from the Sheet: {"keys": [...]} (Triage M, Skipped H, and company|title for each job tab row).
Standard library only. Ad text is untrusted data.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) job-triage/1.0"
UA_BROWSER = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
TODAY = dt.date.today()
DESC_MAX = 7000


def http(url, data=None, timeout=20, tries=3):
    """GET (or POST JSON) with retries and backoff. Returns parsed JSON."""
    body = json.dumps(data).encode() if data is not None else None
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, data=body, headers={
            "User-Agent": UA, "Accept": "application/json",
            **({"Content-Type": "application/json"} if body else {})})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504):
                break
            time.sleep(4 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError) as e:
            last = type(e).__name__
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(last or "failed")


NOTES = {}


def http_text(url, timeout=20):
    """GET an HTML page. LinkedIn answers 429 (or 999) when it rate-limits: wait 15 s and 45 s, then give up."""
    for wait in (15, 45, None):
        req = urllib.request.Request(url, headers={"User-Agent": UA_BROWSER, "Accept": "text/html"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code not in (429, 999) or wait is None:
                raise
            time.sleep(wait)


def text(s):
    s = html.unescape(s or "")
    s = re.sub(r"<(br|/p|/li|/h\d)[^>]*>", "\n", s, flags=re.I)
    s = re.sub(r"<li[^>]*>", "• ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s).strip()
    return s[:DESC_MAX]


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def key(company, title, jid):
    k = f"{slug(company)}|{slug(title)}"
    return f"{k}|{jid}" if jid else k


def title_ok(title, cfg):
    t = (title or "").lower()
    if not any(w in t for w in cfg["title_keep"]):
        return False
    return not any(re.search(r"\b" + re.escape(w) + r"\b", t) for w in cfg["title_drop"])


def loc_ok(loc, cfg):
    l = (loc or "").lower()
    return any(w in l for w in cfg["location_keep"])


def job(source, company, jid, title, location, posted, url, desc, channel):
    return {"source": source, "company": company, "id": str(jid), "title": title.strip(),
            "location": location, "posted": posted.isoformat() if posted else None,
            "url": url, "channel": channel, "key": key(company, title, jid),
            "description": text(desc), "needs_fetch": not text(desc)}


# ---------- sources ----------

def greenhouse(sl, company, cfg):
    d = http(f"https://boards-api.greenhouse.io/v1/boards/{sl}/jobs?content=true")
    out = []
    for j in d.get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        if not (loc_ok(loc, cfg) and title_ok(j.get("title"), cfg)):
            continue
        fp = j.get("first_published") or j.get("updated_at")
        posted = dt.date.fromisoformat(fp[:10]) if fp else None
        out.append(job("greenhouse", company, j["id"], j["title"], loc, posted,
                       j.get("absolute_url"), j.get("content"), "Greenhouse"))
    return out


def lever(sl, company, cfg):
    d = http(f"https://api.lever.co/v0/postings/{sl}?mode=json")
    out = []
    for j in d if isinstance(d, list) else []:
        cats = j.get("categories") or {}
        loc = " / ".join(filter(None, [cats.get("location")] + (cats.get("allLocations") or [])))
        if not (loc_ok(loc, cfg) and title_ok(j.get("text"), cfg)):
            continue
        posted = dt.date.fromtimestamp(j["createdAt"] / 1000) if j.get("createdAt") else None
        lists = "\n".join(f"{l.get('text')}\n{l.get('content')}" for l in j.get("lists") or [])
        desc = (j.get("description") or "") + "\n" + lists + "\n" + (j.get("additional") or "")
        out.append(job("lever", company, j["id"], j["text"], loc, posted,
                       j.get("hostedUrl"), desc, "Lever"))
    return out


def ashby(sl, company, cfg):
    d = http(f"https://api.ashbyhq.com/posting-api/job-board/{sl}?includeCompensation=true")
    out = []
    for j in d.get("jobs", []):
        locs = [j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        loc = " / ".join(filter(None, locs))
        if not (loc_ok(loc, cfg) and title_ok(j.get("title"), cfg)):
            continue
        pa = j.get("publishedAt")
        posted = dt.date.fromisoformat(pa[:10]) if pa else None
        out.append(job("ashby", company, j["id"], j["title"], loc, posted,
                       j.get("jobUrl"), j.get("descriptionHtml") or j.get("descriptionPlain"), "Ashby"))
    return out


def amazon(cfg):
    d = http(cfg["amazon"]["url"])
    out = []
    for j in d.get("jobs", []):
        loc = j.get("normalized_location") or j.get("location") or ""
        if not (loc_ok(loc, cfg) and title_ok(j.get("title"), cfg)):
            continue
        try:
            posted = dt.datetime.strptime(re.sub(r"\s+", " ", j.get("posted_date", "")), "%B %d, %Y").date()
        except ValueError:
            posted = None
        desc = (f"{j.get('description', '')}\nBASIC QUALIFICATIONS\n{j.get('basic_qualifications', '')}"
                f"\nPREFERRED QUALIFICATIONS\n{j.get('preferred_qualifications', '')}")
        out.append(job("amazon", "Amazon", j.get("id_icims") or j.get("id"), j["title"], loc, posted,
                       "https://www.amazon.jobs" + j.get("job_path", ""), desc, "amazon.jobs (account)"))
    return out


def workday_posted(s):
    s = (s or "").lower()
    if "today" in s:
        return TODAY
    if "yesterday" in s:
        return TODAY - dt.timedelta(days=1)
    m = re.search(r"(\d+)\+? days", s)
    return TODAY - dt.timedelta(days=int(m.group(1))) if m else None


def workday(w, cfg, days):
    base = f"https://{w['tenant']}.{w['wd']}.myworkdayjobs.com"
    api = f"{base}/wday/cxs/{w['tenant']}/{w['site']}"
    d = http(f"{api}/jobs", {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": cfg.get("workday_search_text", "engineer")}, tries=2)
    out = []
    for j in d.get("jobPostings", []):
        loc = j.get("locationsText", "")
        posted = workday_posted(j.get("postedOn"))
        if not title_ok(j.get("title"), cfg) or not posted or (TODAY - posted).days > days:
            continue
        time.sleep(3)
        try:
            info = http(f"{api}{j['externalPath']}", tries=3).get("jobPostingInfo", {})
        except RuntimeError:
            info = {}
        loc = info.get("location") or loc
        extra = " ".join(info.get("additionalLocations") or [])
        if not loc_ok(f"{loc} {extra}", cfg):
            continue
        jid = info.get("jobReqId") or j["externalPath"].rsplit("_", 1)[-1]
        url = f"{base}/{w['site']}{j['externalPath']}"
        out.append(job("workday", w["company"], jid, j["title"], loc, posted,
                       url, info.get("jobDescription"), "Workday (account)"))
        WORKDAY_API[url] = f"{api}{j['externalPath']}"
    return out


WORKDAY_API = {}  # ad url -> its cxs JSON url, for the end-of-run retry


def refetch_unread(jobs, wait=60):
    """Fill in ads whose body could not be read (Workday 429s).
    1) Wait for the rate limit to clear, then retry the JSON API with backoff, 10 s apart.
    2) For any still unread, open the ad page in headless Chromium (Playwright, if installed).
    LinkedIn is never opened in a browser here. Returns {"retry": n, "playwright": n, "unread": n}."""
    todo = [j for j in jobs if j["needs_fetch"] and j["source"] != "linkedin"]
    stats = {"retry": 0, "playwright": 0, "unread": 0}
    if not todo:
        return stats
    time.sleep(wait)
    for j in todo:
        api = WORKDAY_API.get(j["url"])
        if not api:
            continue
        try:
            info = http(api, tries=4).get("jobPostingInfo", {})
            j["description"] = text(info.get("jobDescription"))
        except RuntimeError:
            pass
        if j["description"]:
            j["needs_fetch"], j["fetched_by"] = False, "retry"
            stats["retry"] += 1
        time.sleep(10)
    todo = [j for j in todo if j["needs_fetch"]]
    if todo:
        stats["playwright"] = playwright_fetch(todo)
    stats["unread"] = sum(j["needs_fetch"] for j in todo)
    return stats


# Where the ad body sits on each kind of page; the first that appears wins.
PW_SELECTORS = ['[data-automation-id="jobPostingDescription"]', "main", "body"]


def playwright_fetch(todo):
    """Headless Chromium fallback. Reads the page text only: no clicks, no sign-in, no forms."""
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
    except ImportError:
        NOTES["playwright"] = "not installed"
        return 0
    n = 0
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(user_agent=UA_BROWSER, locale="en-IE")
            for j in todo:
                try:
                    page.goto(j["url"], wait_until="domcontentloaded", timeout=45000)
                    for sel in PW_SELECTORS:
                        try:
                            page.wait_for_selector(sel, timeout=20000 if sel == PW_SELECTORS[0] else 3000)
                            body = page.inner_text(sel)
                        except PWTimeout:
                            continue
                        if re.search(r"security check|captcha|unusual activity|verify you are human", body[:2000], re.I):
                            # Bot check: never try to get past it. Note it and leave the ad unread.
                            NOTES["playwright"] = f"bot check on {j['company']}, left unread"
                            break
                        if len(body.strip()) > 300:  # skip error or blank shells
                            j["description"] = text(html.escape(body).replace("\n", "<br>"))
                            j["needs_fetch"], j["fetched_by"] = False, "playwright"
                            n += 1
                            break
                except Exception as e:
                    NOTES.setdefault("playwright", f"error on {j['key']}: {type(e).__name__}")
                time.sleep(8)
            browser.close()
    except Exception as e:
        NOTES["playwright"] = f"FAILED {type(e).__name__}: {e}"
    return n


def linkedin(cfg, seen, days):
    """LinkedIn's public (signed-out) job search. Unofficial: on a block, keep what was collected."""
    out = []
    try:
        _linkedin(cfg, seen, days, out)
    except Exception as e:
        NOTES["linkedin"] = f"partial: {e}"
    return out


def _linkedin(cfg, seen, days, out):
    from urllib.parse import quote
    li = cfg["linkedin"]
    tpr = "r86400" if days <= 1 else f"r{days * 86400}"
    cards, ids = [], set()
    for q in li["queries"]:
        for page in range(li["pages"]):
            url = ("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
                   f"?keywords={quote(q)}&location={quote(li['location'])}&f_TPR={tpr}&sortBy=DD&start={page * 10}")
            body = http_text(url)
            found = 0
            for c in body.split("<li>")[1:]:
                m = re.search(r"jobPosting:(\d+)", c)
                if not m or m.group(1) in ids:
                    continue
                g = lambda pat: html.unescape(re.sub(r"\s+", " ", (re.search(pat, c, re.S) or [None, ""])[1])).strip()
                cards.append({"id": m.group(1), "title": g(r'base-search-card__title">(.*?)<'),
                              "company": g(r'base-search-card__subtitle">.*?>(.*?)<'),
                              "location": g(r'job-search-card__location">(.*?)<'),
                              "date": g(r'datetime="([^"]+)"')})
                ids.add(m.group(1))
                found += 1
            time.sleep(3)
            if found < 10:
                break
    for c in cards:
        if len(out) >= li["max_ads"]:
            break
        if not (title_ok(c["title"], cfg) and loc_ok(c["location"], cfg)):
            continue
        j = job("linkedin", c["company"], c["id"], c["title"], c["location"],
                dt.date.fromisoformat(c["date"]) if c["date"] else None,
                f"https://www.linkedin.com/jobs/view/{c['id']}/", "", "LinkedIn (check apply type)")
        if is_seen(j, seen):
            continue
        body = http_text(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{c['id']}")
        d = re.search(r"show-more-less-html__markup[^>]*>(.*?)</div>", body, re.S)
        crit = " | ".join(f"{a.strip()}: {b.strip()}" for a, b in re.findall(
            r'description__job-criteria-subheader">\s*(.*?)\s*<.*?description__job-criteria-text[^>]*>\s*(.*?)\s*<', body, re.S))
        desc = (crit + "\n" + (d.group(1) if d else "")) if (d or crit) else ""
        j["description"] = text(desc)
        j["needs_fetch"] = not j["description"]
        out.append(j)
        time.sleep(3)


# ---------- dedupe ----------

def norm(part):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]", "-", (part or "").lower())).strip("-")


def parse_key(k):
    parts = (k or "").split("|")
    co = norm(parts[0]) if parts else ""
    return {"co": co.split("-")[0] if co else "", "title": norm(parts[1]) if len(parts) > 1 else "",
            "id": norm(parts[2]) if len(parts) > 2 else ""}


def load_seen(path):
    """Seen file: {"keys": ["company|title|id", ...]} built from the Triage, Skipped and job tabs."""
    if not path or not path.exists():
        return {"ids": set(), "pairs": []}
    keys = [parse_key(k) for k in json.loads(path.read_text()).get("keys", [])]
    return {"ids": {k["id"] for k in keys if k["id"]}, "pairs": [(k["co"], k["title"]) for k in keys if k["title"]]}


def is_seen(j, seen):
    """Same posting id, or same company (first word) and the same or a containing title.
    Key formats in the Sheet vary ("amazon-web-services--aws-" vs "amazon"), so match loosely."""
    k = parse_key(j["key"])
    if k["id"] and k["id"] in seen["ids"]:
        return True
    for co, title in seen["pairs"]:
        if co != k["co"]:
            continue
        if title == k["title"] or (min(len(title), len(k["title"])) >= 15
                                    and (title.startswith(k["title"]) or k["title"].startswith(title))):
            return True
    return False


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--seen", type=Path)
    ap.add_argument("--out", type=Path, default=HERE / "state" / "candidates.json")
    ap.add_argument("--limit", type=int, default=40)
    only = ap.add_mutually_exclusive_group()
    only.add_argument("--no-linkedin", action="store_true", help="skip LinkedIn's public search")
    only.add_argument("--sources", help="fetch only these, comma-separated: greenhouse, lever, ashby, amazon, workday, linkedin")
    ap.add_argument("--recheck", type=Path, help="no fetching: list which jobs in this candidates file are still not in --seen")
    a = ap.parse_args()
    cfg = json.loads((HERE / "sources.json").read_text())
    every = {"greenhouse", "lever", "ashby", "amazon", "workday", "linkedin"}
    use = set(a.sources.split(",")) if a.sources else every
    if use - every:
        sys.exit(f"fetch_jobs: unknown source {sorted(use - every)}")
    for name in every - use - {"amazon"}:
        cfg[name] = [] if name == "workday" else {}
    # Without a fresh seen file every ad looks new and the run wastes tokens on duplicates.
    if not a.seen or not a.seen.exists() or time.time() - a.seen.stat().st_mtime > 30 * 60:
        sys.exit("fetch_jobs: --seen file missing or older than 30 minutes. Write seen.json from the "
                 "Sheet first (job-triage Step 0), then run this.")

    seen = load_seen(a.seen)
    if a.recheck:  # run while holding the Sheet lock: another run may have added rows since the fetch
        kept = {"ids": set(seen["ids"]), "pairs": list(seen["pairs"])}
        for j in json.loads(a.recheck.read_text())["jobs"]:
            dupe = is_seen(j, kept)
            print("DUPLICATE" if dupe else "NEW", j["key"])
            if not dupe:
                k = parse_key(j["key"])
                kept["ids"].add(k["id"])
                kept["pairs"].append((k["co"], k["title"]))
        return
    tasks = [("greenhouse:" + s, greenhouse, (s, n, cfg)) for s, n in cfg["greenhouse"].items()]
    tasks += [("lever:" + s, lever, (s, n, cfg)) for s, n in cfg["lever"].items()]
    tasks += [("ashby:" + s, ashby, (s, n, cfg)) for s, n in cfg["ashby"].items()]
    if "amazon" in use:
        tasks += [("amazon", amazon, (cfg,))]
    if cfg.get("linkedin") and not a.no_linkedin:
        tasks += [("linkedin", linkedin, (cfg, seen, a.days))]

    status, found = {}, []
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(fn, *args): name for name, fn, args in tasks}
        # Workday rate-limits: one site at a time, 3 s apart, while the others run.
        for w in cfg["workday"]:
            name = f"workday:{w['tenant']}"
            try:
                r = workday(w, cfg, a.days)
                status[name] = f"ok {len(r)}"
                found += r
            except Exception as e:  # skip the site, keep going
                status[name] = f"FAILED {e}"
            time.sleep(3)
        for f in cf.as_completed(futs):
            name = futs[f]
            try:
                r = f.result()
                status[name] = NOTES.get(name, "ok") + f" ({len(r)})" if name in NOTES else f"ok {len(r)}"
                found += r
            except Exception as e:
                status[name] = f"FAILED {e}"

    # A Workday site whose job list failed (usually 429) gets one more try at the end.
    # The LinkedIn pass above takes minutes, which gives the rate limit time to clear.
    retry_sites = [w for w in cfg["workday"] if status[f"workday:{w['tenant']}"].startswith("FAILED")]
    if retry_sites:
        time.sleep(60)
    for w in retry_sites:
        name = f"workday:{w['tenant']}"
        try:
            r = workday(w, cfg, a.days)
            status[name] = f"ok {len(r)} (on retry)"
            found += r
        except Exception as e:
            status[name] = f"FAILED {e} (after retry)"
        time.sleep(15)

    fresh, dupes, old = [], 0, 0
    uniq = {}
    for j in found:
        uniq.setdefault(j["key"], j)
    for j in uniq.values():
        if is_seen(j, seen):
            dupes += 1
            continue
        if j["posted"] and (TODAY - dt.date.fromisoformat(j["posted"])).days > a.days:
            old += 1
            continue
        fresh.append(j)
    fresh.sort(key=lambda j: j["posted"] or "", reverse=True)
    over = max(0, len(fresh) - a.limit)
    fresh = fresh[:a.limit]
    refetch = refetch_unread(fresh)
    if "playwright" in NOTES:
        status["playwright"] = NOTES["playwright"]

    summary = {"run_at": dt.datetime.now().isoformat(timespec="seconds"), "days": a.days,
               "seconds": round(time.time() - t0, 1), "matched": len(uniq), "already_seen": dupes,
               "too_old": old, "over_limit": over, "new": len(fresh), "refetch": refetch,
               "failed_sources": sorted(k for k, v in status.items() if v.startswith(("FAILED", "partial"))),
               "sources": dict(sorted(status.items()))}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"summary": summary, "jobs": fresh}, indent=1, ensure_ascii=False))
    logs = HERE / "logs"
    logs.mkdir(exist_ok=True)
    (logs / f"fetch-{TODAY.isoformat()}.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k != "sources"}))
    for j in fresh:
        print(f"{j['posted']} | {j['company']} | {j['title']} | {j['location']} | {j['channel']}")


if __name__ == "__main__":
    sys.exit(main())
