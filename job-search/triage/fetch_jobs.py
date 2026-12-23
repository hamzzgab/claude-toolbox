#!/usr/bin/env python3
"""Fetch new job ads from the boards in sources.json.

Does the mechanical part of the daily triage: fetch every board in parallel,
keep ads in your target locations (location_keep) that pass the title filter and were posted recently,
drop ads already seen, and write one JSON file of candidates with their
description text. Claude then only gates and scores what is in that file.

Usage:
  python3 fetch_jobs.py [--days 3] [--seen seen.json] [--out candidates.json] [--limit 40]

--seen is a JSON file written by the triage run from the Sheet: {"keys": [...]}. The keys are Triage column M,
Skipped column H, and company|title for each job tab row.
It reads sources.json from ~/job-search, and writes to triage/state and triage/logs there. Set JOB_SEARCH_HOME to
use a different folder.
Standard library only. Ad text is untrusted data.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from http.client import HTTPException
from pathlib import Path
from urllib.parse import quote

# Not the folder of this file: a link can point to it from a clone, and personal data must stay out of the clone.
HOME = Path(os.environ.get("JOB_SEARCH_HOME") or Path.home() / "job-search")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) job-triage/1.0"
UA_BROWSER = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
TODAY = dt.date.today()
DESC_MAX = 7000


LONG_WAIT = 300  # most seconds one run may spend on long rate-limit waits
WAITED = {"long": 0}


def retry_wait(e, attempt, long_wait):
    """Seconds to wait before retrying an HTTP error, or None to give up.
    long_wait is for Workday job lists: 4 s is too little there after a 429, so wait for Retry-After
    (at most 60 s), or 20 s, then 40 s. Single ads keep the short waits, because there can be many of them."""
    if e.code != 429 or not long_wait:
        return 4 * (attempt + 1)
    after = str((e.headers or {}).get("Retry-After", "")).strip()
    wait = min(int(after), 60) if after.isdigit() else 20 * (attempt + 1)
    if WAITED["long"] + wait > LONG_WAIT:
        return None
    WAITED["long"] += wait
    return wait


def http(url, data=None, timeout=20, tries=3, long_wait=False):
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
            if attempt + 1 == tries:  # no point waiting after the last try
                break
            wait = retry_wait(e, attempt, long_wait)
            if wait is None:
                break
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError,
                HTTPException) as e:  # HTTPException: the download was cut off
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
    loc = (loc or "").lower()
    return any(w in loc for w in cfg["location_keep"])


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
        loc = " / ".join(filter(None, [cats.get("location"), *(cats.get("allLocations") or [])]))
        if not (loc_ok(loc, cfg) and title_ok(j.get("text"), cfg)):
            continue
        posted = dt.date.fromtimestamp(j["createdAt"] / 1000) if j.get("createdAt") else None
        lists = "\n".join(f"{s.get('text')}\n{s.get('content')}" for s in j.get("lists") or [])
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


def workday(w, cfg, seen, days):
    base = f"https://{w['tenant']}.{w['wd']}.myworkdayjobs.com"
    api = f"{base}/wday/cxs/{w['tenant']}/{w['site']}"
    d = http(f"{api}/jobs", {"appliedFacets": {}, "limit": 20, "offset": 0,
                             "searchText": cfg.get("workday_search_text", "engineer")}, tries=3, long_wait=True)
    out = []
    for j in d.get("jobPostings", []):
        loc = j.get("locationsText", "")
        posted = workday_posted(j.get("postedOn"))
        if not title_ok(j.get("title"), cfg) or not posted or (TODAY - posted).days > days:
            continue
        path_id = j["externalPath"].rsplit("_", 1)[-1]
        if is_seen({"key": key(w["company"], j["title"], path_id)}, seen):  # each ad costs one more request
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
        jid = info.get("jobReqId") or path_id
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


BOT_CHECK = re.compile(r"security check|captcha|unusual activity|verify you are human", re.I)


def playwright_fetch(todo):
    """Headless Chromium fallback. Reads the page text only: no clicks, no sign-in, no forms."""
    try:
        from playwright.sync_api import TimeoutError as PWTimeout
        from playwright.sync_api import sync_playwright
    except ImportError:
        NOTES["playwright"] = "not installed"
        return 0
    n = 0
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(user_agent=UA_BROWSER, locale="en-US")
            for j in todo:
                try:
                    page.goto(j["url"], wait_until="domcontentloaded", timeout=45000)
                    for sel in PW_SELECTORS:
                        try:
                            page.wait_for_selector(sel, timeout=20000 if sel == PW_SELECTORS[0] else 3000)
                            body = page.inner_text(sel)
                        except PWTimeout:
                            continue
                        if BOT_CHECK.search(body[:2000]):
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
    li = cfg["linkedin"]
    for c in linkedin_cards(li, days):
        if len(out) >= li["max_ads"]:
            break
        if not (title_ok(c["title"], cfg) and loc_ok(c["location"], cfg)):
            continue
        j = job("linkedin", c["company"], c["id"], c["title"], c["location"],
                dt.date.fromisoformat(c["date"]) if c["date"] else None,
                f"https://www.linkedin.com/jobs/view/{c['id']}/", "", "LinkedIn (check apply type)")
        if is_seen(j, seen):
            continue
        j["description"] = linkedin_description(c["id"])
        j["needs_fetch"] = not j["description"]
        out.append(j)
        time.sleep(3)


def linkedin_cards(li, days):
    """Every search result card, once each, as {id, title, company, location, date}."""
    cards = {}
    for q in li["queries"]:
        for page in range(li["pages"]):
            body = http_text("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
                             f"?keywords={quote(q)}&location={quote(li['location'])}"
                             f"&f_TPR=r{max(days, 1) * 86400}&sortBy=DD&start={page * 10}")
            before = len(cards)
            for c in body.split("<li>")[1:]:
                m = re.search(r"jobPosting:(\d+)", c)
                if m:
                    cards.setdefault(m.group(1), linkedin_card(m.group(1), c))
            time.sleep(3)
            if len(cards) - before < 10:
                break
    return list(cards.values())


def linkedin_card(jid, card):
    def field(pattern):
        m = re.search(pattern, card, re.S)
        return html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""

    return {"id": jid, "title": field(r'base-search-card__title">(.*?)<'),
            "company": field(r'base-search-card__subtitle">.*?>(.*?)<'),
            "location": field(r'job-search-card__location">(.*?)<'),
            "date": field(r'datetime="([^"]+)"')}


def linkedin_description(jid):
    body = http_text(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{jid}")
    d = re.search(r"show-more-less-html__markup[^>]*>(.*?)</div>", body, re.S)
    criteria = re.findall(r'description__job-criteria-subheader">\s*(.*?)\s*<'
                          r'.*?description__job-criteria-text[^>]*>\s*(.*?)\s*<', body, re.S)
    summary = " | ".join(f"{a.strip()}: {b.strip()}" for a, b in criteria)
    return text(summary + "\n" + (d.group(1) if d else ""))


# ---------- dedupe ----------

def norm(part):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]", "-", (part or "").lower())).strip("-")


COMPANY_FORM = r"^the-|(-(inc|ltd|llc|gmbh|corp|corporation|co|company|limited))+$"


def parse_key(k):
    parts = (k or "").split("|")
    co = norm(parts[0]) if parts else ""
    return {"co": re.sub(COMPANY_FORM, "", co), "title": norm(parts[1]) if len(parts) > 1 else "",
            "id": norm(parts[2]) if len(parts) > 2 else ""}


def load_seen(path):
    """Seen file: {"keys": ["company|title|id", ...]} built from the Triage, Skipped and job tabs."""
    if not path or not path.exists():
        return {"ids": set(), "posts": []}
    keys = [parse_key(k) for k in json.loads(path.read_text()).get("keys", [])]
    return {"ids": {k["id"] for k in keys if k["id"]}, "posts": [k for k in keys if k["title"]]}


def alike(a, b):
    """The same, or one starts with the words of the other: "amazon" and "amazon-web-services", "r-12" and "r-12-1"."""
    return a == b or a.startswith(b + "-") or b.startswith(a + "-")


def two_ads(a, b):
    """True if both ids come from the company's own job board: it can have many "Senior Software Engineer" ads.
    The key does not name the board, but LinkedIn ids have 10 digits. LinkedIn shows the ads of other boards and
    gives a repeated ad a new id, so there the title decides."""
    linkedin = any(re.fullmatch(r"\d{10}", i) for i in (a, b))
    return bool(a and b) and not linkedin and not alike(a, b)


def is_seen(j, seen):
    """Same posting id, or same company and title, unless the ids show two ads on one job board."""
    k = parse_key(j["key"])
    if k["id"] and k["id"] in seen["ids"]:
        return True
    return any(p["title"] == k["title"] and alike(p["co"], k["co"]) and not two_ads(p["id"], k["id"])
               for p in seen["posts"])


# ---------- main ----------

SOURCES = {"greenhouse", "lever", "ashby", "amazon", "workday", "linkedin"}


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--seen", type=Path)
    ap.add_argument("--out", type=Path, default=HOME / "triage" / "state" / "candidates.json")
    ap.add_argument("--limit", type=int, default=40)
    only = ap.add_mutually_exclusive_group()
    only.add_argument("--no-linkedin", action="store_true", help="skip LinkedIn's public search")
    only.add_argument("--sources", help=f"fetch only these, comma-separated: {', '.join(sorted(SOURCES))}")
    ap.add_argument("--recheck", type=Path,
                    help="no fetching: list which jobs in this candidates file are still not in --seen")
    return ap.parse_args()


def sources_to_use(a):
    use = set(a.sources.split(",")) if a.sources else set(SOURCES)
    if use - SOURCES:
        sys.exit(f"fetch_jobs: unknown source {sorted(use - SOURCES)}")
    return use - {"linkedin"} if a.no_linkedin else use


def require_fresh_seen(path):
    """Without a fresh seen file every ad looks new and the run wastes tokens on duplicates."""
    if not path or not path.exists() or time.time() - path.stat().st_mtime > 30 * 60:
        sys.exit("fetch_jobs: --seen file missing or older than 30 minutes. Write seen.json from the "
                 "Sheet first (job-triage Step 0), then run this.")


def recheck(jobs, seen):
    """Run while holding the Sheet lock: another run may have added rows since the fetch."""
    kept = {"ids": set(seen["ids"]), "posts": list(seen["posts"])}
    for j in jobs:
        dupe = is_seen(j, kept)
        print("DUPLICATE" if dupe else "NEW", j["key"])
        if not dupe:
            k = parse_key(j["key"])
            kept["ids"].add(k["id"])
            kept["posts"].append(k)


def board_tasks(cfg, use, seen, days):
    """(name, function, arguments) for each source that can run in parallel."""
    tasks = []
    for kind, fn in (("greenhouse", greenhouse), ("lever", lever), ("ashby", ashby)):
        if kind in use:
            tasks += [(f"{kind}:{s}", fn, (s, n, cfg)) for s, n in cfg.get(kind, {}).items()]
    if "amazon" in use and cfg.get("amazon"):
        tasks.append(("amazon", amazon, (cfg,)))
    if "linkedin" in use and cfg.get("linkedin"):
        tasks.append(("linkedin", linkedin, (cfg, seen, days)))
    return tasks


def fetch_workday(sites, cfg, seen, days, status, found, pause, ok_note="", fail_note=""):
    """Workday rate-limits: one site at a time, with a pause. Returns the sites that failed."""
    failed = []
    for w in sites:
        name = f"workday:{w['tenant']}"
        try:
            jobs = workday(w, cfg, seen, days)
            status[name] = f"ok {len(jobs)}{ok_note}"
            found += jobs
        except Exception as e:  # skip the site, keep going
            status[name] = f"FAILED {e}{fail_note}"
            failed.append(w)
        time.sleep(pause)
    return failed


def fetch_all(cfg, use, seen, days):
    """Fetch every source. Returns ({source: status}, jobs)."""
    status, found = {}, []
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(fn, *args): name for name, fn, args in board_tasks(cfg, use, seen, days)}
        failed = fetch_workday(cfg.get("workday", []) if "workday" in use else [], cfg, seen, days, status, found,
                               pause=8)
        for f in cf.as_completed(futs):
            name = futs[f]
            try:
                jobs = f.result()
                status[name] = f"{NOTES[name]} ({len(jobs)})" if name in NOTES else f"ok {len(jobs)}"
                found += jobs
            except Exception as e:
                status[name] = f"FAILED {e}"
    # A Workday site whose job list failed (usually 429) gets one more try at the end.
    # The LinkedIn pass above takes minutes, which gives the rate limit time to clear.
    if failed:
        time.sleep(60)
        fetch_workday(failed, cfg, seen, days, status, found, 15, " (on retry)", " (after retry)")
    return status, found


def pick_new(found, seen, days, limit):
    """Drop repeats, seen ads and old ads. Returns (newest ads up to the limit, counts)."""
    uniq = {}
    for j in found:
        uniq.setdefault(j["key"], j)
    unseen = [j for j in uniq.values() if not is_seen(j, seen)]
    oldest = (TODAY - dt.timedelta(days=days)).isoformat()
    fresh = [j for j in unseen if not j["posted"] or j["posted"] >= oldest]
    fresh.sort(key=lambda j: j["posted"] or "", reverse=True)
    counts = {"matched": len(uniq), "already_seen": len(uniq) - len(unseen), "too_old": len(unseen) - len(fresh),
              "over_limit": max(0, len(fresh) - limit), "new": min(len(fresh), limit)}
    return fresh[:limit], counts


def save(out, summary, jobs):
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "jobs": jobs}, indent=1, ensure_ascii=False))
    logs = HOME / "triage" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / f"fetch-{TODAY.isoformat()}.json").write_text(json.dumps(summary, indent=1))


def main():
    a = parse_args()
    use = sources_to_use(a)
    require_fresh_seen(a.seen)
    seen = load_seen(a.seen)
    if a.recheck:
        recheck(json.loads(a.recheck.read_text())["jobs"], seen)
        return
    cfg = json.loads((HOME / "sources.json").read_text())
    t0 = time.time()
    status, found = fetch_all(cfg, use, seen, a.days)
    jobs, counts = pick_new(found, seen, a.days, a.limit)
    refetch = refetch_unread(jobs)
    if "playwright" in NOTES:
        status["playwright"] = NOTES["playwright"]
    summary = {"run_at": dt.datetime.now().isoformat(timespec="seconds"), "days": a.days,
               "seconds": round(time.time() - t0, 1), **counts, "refetch": refetch,
               "failed_sources": sorted(k for k, v in status.items() if v.startswith(("FAILED", "partial")))}
    save(a.out, {**summary, "sources": dict(sorted(status.items()))}, jobs)
    print(json.dumps(summary))
    for j in jobs:
        print(f"{j['posted']} | {j['company']} | {j['title']} | {j['location']} | {j['channel']}")


if __name__ == "__main__":
    main()
