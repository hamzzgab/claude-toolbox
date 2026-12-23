"""Tests for fetch_jobs.py. No test uses the network: every HTTP call is replaced."""
import datetime as dt
import http.client
import io
import json
import os
import sys
import time
import types
import urllib.error

import pytest

import fetch_jobs as fj

TODAY = fj.TODAY.isoformat()

NOTHING_SEEN = {"ids": set(), "posts": []}


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(fj.time, "sleep", lambda s: None)
    fj.NOTES.clear()
    fj.WORKDAY_API.clear()
    fj.WAITED["long"] = 0

    def no_network(*a, **k):
        raise AssertionError("a test tried to use the network")

    monkeypatch.setattr(fj.urllib.request, "urlopen", no_network)


@pytest.fixture
def cfg():
    return {"title_keep": ["engineer"], "title_drop": ["sales", "manager"], "location_keep": ["springfield"],
            "greenhouse": {"acme": "Acme"}, "lever": {}, "ashby": {}, "workday": [],
            "amazon": {"url": "https://example.com/amazon"},
            "linkedin": {"queries": ["engineer"], "location": "Springfield", "pages": 2, "max_ads": 5}}


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code):
    return urllib.error.HTTPError("https://example.com", code, "error", {}, None)


def replies(monkeypatch, *items):
    """Make urlopen return or raise each item in turn. Returns the list of requests made."""
    queue, calls = list(items), []

    def fake(req, timeout=None):
        calls.append(req)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return Reply(item)

    monkeypatch.setattr(fj.urllib.request, "urlopen", fake)
    return calls


# ---------- HTTP ----------

def test_http_retries_a_rate_limit_then_succeeds(monkeypatch):
    calls = replies(monkeypatch, http_error(429), b'{"ok": 1}')
    assert fj.http("https://example.com") == {"ok": 1}
    assert len(calls) == 2


def rate_limited(retry_after):
    return urllib.error.HTTPError("https://example.com", 429, "slow down", {"Retry-After": retry_after}, None)


@pytest.fixture
def waits(monkeypatch):
    out = []
    monkeypatch.setattr(fj.time, "sleep", out.append)
    return out


def test_long_wait_follows_retry_after_up_to_a_minute(monkeypatch, waits):
    replies(monkeypatch, rate_limited("30"), rate_limited("3600"), b'{"ok": 1}')
    assert fj.http("https://example.com", long_wait=True) == {"ok": 1}
    assert waits == [30, 60]


def test_long_wait_backs_off_and_skips_the_last_wait(monkeypatch, waits):
    replies(monkeypatch, http_error(429), http_error(429), http_error(429))
    with pytest.raises(RuntimeError, match="HTTP 429"):
        fj.http("https://example.com", long_wait=True)
    assert waits == [20, 40]


def test_single_ads_keep_the_short_waits(monkeypatch, waits):
    replies(monkeypatch, rate_limited("60"), http_error(503), b'{"ok": 1}')
    assert fj.http("https://example.com") == {"ok": 1}
    assert waits == [4, 8]


def test_long_waits_stop_at_the_limit_for_the_run(monkeypatch, waits):
    fj.WAITED["long"] = fj.LONG_WAIT - 30
    calls = replies(monkeypatch, http_error(429), http_error(429))
    with pytest.raises(RuntimeError, match="HTTP 429"):
        fj.http("https://example.com", long_wait=True)
    assert waits == [20] and len(calls) == 2


def test_workday_uses_long_waits_for_the_job_list_only(monkeypatch, cfg):
    seen = []

    def fake(url, data=None, **k):
        seen.append(k.get("long_wait", False))
        return {"jobPostings": [{"title": "Engineer", "postedOn": "Posted Today", "externalPath": "/job/x_1",
                                 "locationsText": "Springfield"}]} if data else {}

    monkeypatch.setattr(fj, "http", fake)
    fj.workday({"tenant": "t", "wd": "wd1", "site": "s", "company": "T"}, cfg, NOTHING_SEEN, 3)
    assert seen == [True, False]


def test_http_does_not_retry_a_missing_page(monkeypatch):
    calls = replies(monkeypatch, http_error(404))
    with pytest.raises(RuntimeError, match="HTTP 404"):
        fj.http("https://example.com")
    assert len(calls) == 1


def test_http_gives_up_on_bad_json(monkeypatch):
    replies(monkeypatch, b"<html>", b"<html>")
    with pytest.raises(RuntimeError, match="JSONDecodeError"):
        fj.http("https://example.com", tries=2)


def test_http_retries_a_download_that_was_cut_off(monkeypatch):
    calls = replies(monkeypatch, http.client.IncompleteRead(b"{"), b'{"ok": 1}')
    assert fj.http("https://example.com") == {"ok": 1}
    assert len(calls) == 2


def test_http_posts_json(monkeypatch):
    calls = replies(monkeypatch, b"{}")
    fj.http("https://example.com", {"a": 1})
    assert calls[0].data == b'{"a": 1}'
    assert calls[0].get_header("Content-type") == "application/json"


def test_http_text_retries_linkedin_blocks_then_raises(monkeypatch):
    replies(monkeypatch, http_error(999), b"page")
    assert fj.http_text("https://example.com") == "page"
    calls = replies(monkeypatch, http_error(429), http_error(429), http_error(429))
    with pytest.raises(urllib.error.HTTPError):
        fj.http_text("https://example.com")
    assert len(calls) == 3


# ---------- text, filters, keys ----------

def test_text_strips_tags_and_keeps_bullets():
    assert fj.text("<p>Hi &amp; bye</p><ul><li>One</li></ul>") == "Hi & bye\n • One"
    assert fj.text(None) == ""
    assert len(fj.text("x" * 9000)) == fj.DESC_MAX


@pytest.mark.parametrize("title,ok", [
    ("Software Engineer", True), ("Sales Engineer", False), ("Designer", False), (None, False),
    ("Engineer, Salesforce", True),  # a drop word must match a whole word
])
def test_title_filter(cfg, title, ok):
    assert fj.title_ok(title, cfg) is ok


def test_location_filter(cfg):
    assert fj.loc_ok("Springfield, USA", cfg)
    assert not fj.loc_ok("Shelbyville", cfg)
    assert not fj.loc_ok(None, cfg)


def test_key():
    assert fj.key("Acme, Inc.", "Engineer (II)", 7) == "acme-inc|engineer-ii|7"
    assert fj.key("Acme", "Engineer", "") == "acme|engineer"


@pytest.mark.parametrize("words,days", [("Posted Today", 0), ("Posted Yesterday", 1), ("Posted 5 Days Ago", 5),
                                        ("Posted 30+ Days Ago", 30)])
def test_workday_posted(words, days):
    assert fj.workday_posted(words) == fj.TODAY - dt.timedelta(days=days)


def test_workday_posted_unknown():
    assert fj.workday_posted("soon") is None


# ---------- sources ----------

def test_greenhouse_keeps_only_matching_ads(monkeypatch, cfg):
    def ad(i, title, place):
        return {"id": i, "title": title, "location": {"name": place}, "content": "Body",
                "first_published": "2026-01-02T00:00:00Z", "absolute_url": f"https://example.com/{i}"}

    monkeypatch.setattr(fj, "http", lambda url: {"jobs": [
        ad(1, "Engineer", "Springfield"), ad(2, "Engineer", "Shelbyville"), ad(3, "Sales Manager", "Springfield")]})
    [j] = fj.greenhouse("acme", "Acme", cfg)
    assert (j["key"], j["posted"], j["needs_fetch"]) == ("acme|engineer|1", "2026-01-02", False)


def test_lever(monkeypatch, cfg):
    monkeypatch.setattr(fj, "http", lambda url: [
        {"id": "a", "text": "Engineer", "categories": {"location": "Remote", "allLocations": ["Springfield"]},
         "createdAt": 1767312000000, "lists": [{"text": "Needs", "content": "<li>Python</li>"}],
         "description": "Intro", "hostedUrl": "https://example.com/a"},
        {"id": "b", "text": "Engineer", "categories": {"location": "Shelbyville"}}])
    [j] = fj.lever("acme", "Acme", cfg)
    assert "Python" in j["description"] and j["location"] == "Remote / Springfield"
    monkeypatch.setattr(fj, "http", lambda url: {"error": "not found"})
    assert fj.lever("acme", "Acme", cfg) == []


def test_ashby_reads_secondary_locations(monkeypatch, cfg):
    monkeypatch.setattr(fj, "http", lambda url: {"jobs": [
        {"id": "a", "title": "Engineer", "location": "Remote", "secondaryLocations": [{"location": "Springfield"}],
         "publishedAt": "2026-01-02T00:00:00Z", "descriptionHtml": "Body"},
        {"id": "b", "title": "Engineer", "location": "Shelbyville"}]})
    [j] = fj.ashby("acme", "Acme", cfg)
    assert j["posted"] == "2026-01-02"


def test_amazon_handles_a_bad_date(monkeypatch, cfg):
    def ad(i, posted, place="Springfield"):
        return {"id_icims": i, "title": "Engineer", "location": place, "posted_date": posted, "job_path": f"/{i}"}

    monkeypatch.setattr(fj, "http", lambda url: {"jobs": [
        ad(1, "January  2, 2026"), ad(2, "unknown"), ad(3, "January 2, 2026", "Shelbyville")]})
    assert [j["posted"] for j in fj.amazon(cfg)] == ["2026-01-02", None]


WD = {"company": "Acme", "tenant": "acme", "wd": "wd1", "site": "Jobs"}


def workday_ad(**kw):
    return {"title": "Engineer", "locationsText": "2 Locations", "postedOn": "Posted Today",
            "externalPath": "/job/Engineer_R1", **kw}


def test_workday_uses_the_configured_search_text(monkeypatch, cfg):
    sent = []

    def fake(url, data=None, **k):
        if data is not None:
            sent.append(data["searchText"])
            return {"jobPostings": [workday_ad(), workday_ad(postedOn="Posted 30+ Days Ago"),
                                    workday_ad(title="Sales Manager")]}
        return {"jobPostingInfo": {"location": "Remote", "additionalLocations": ["Springfield"],
                                   "jobReqId": "R1", "jobDescription": "Body"}}

    monkeypatch.setattr(fj, "http", fake)
    [j] = fj.workday(WD, {**cfg, "workday_search_text": "engineer springfield"}, NOTHING_SEEN, 3)
    assert sent == ["engineer springfield"]
    assert j["url"] in fj.WORKDAY_API and not j["needs_fetch"]


def test_workday_keeps_an_unread_ad_and_drops_other_places(monkeypatch, cfg):
    def fake(url, data=None, **k):
        if data is not None:
            return {"jobPostings": [workday_ad(locationsText="Springfield"), workday_ad(locationsText="Shelbyville")]}
        raise RuntimeError("HTTP 429")

    monkeypatch.setattr(fj, "http", fake)
    [j] = fj.workday(WD, cfg, NOTHING_SEEN, 3)
    assert j["needs_fetch"] and j["id"] == "R1"


def test_workday_does_not_open_a_seen_ad(monkeypatch, tmp_path, cfg):
    opened = []

    def fake(url, data=None, **k):
        if data is not None:
            return {"jobPostings": [workday_ad(), workday_ad(externalPath="/job/Engineer_R2-1"),
                                    workday_ad(externalPath="/job/Engineer_R3")]}
        opened.append(url.rsplit("_", 1)[-1])
        return {"jobPostingInfo": {"location": "Springfield", "jobReqId": "R3", "jobDescription": "Body"}}

    monkeypatch.setattr(fj, "http", fake)
    [j] = fj.workday(WD, cfg, fj.load_seen(seen_file(tmp_path, ["acme|engineer|R1", "acme|engineer|R2"])), 3)
    assert opened == ["R3"] and j["id"] == "R3"


CARD = ('<li><div data-entity-urn="urn:li:jobPosting:{id}"><h3 class="base-search-card__title">{title}</h3>'
        '<h4 class="base-search-card__subtitle"><a>Acme</a></h4>'
        '<span class="job-search-card__location">{place}</span><time datetime="2026-01-02"></time></div>')
AD = ('<div class="show-more-less-html__markup x">The body</div>'
      '<h3 class="description__job-criteria-subheader">Level</h3>'
      '<span class="description__job-criteria-text x">Mid</span>')


def test_linkedin_reads_matching_cards(monkeypatch, cfg):
    cards = (CARD.format(id=1, title="Engineer", place="Springfield") + CARD.format(id=1, title="Engineer", place="Springfield")
             + CARD.format(id=2, title="Engineer", place="Shelbyville") + CARD.format(id=3, title="Engineer", place="Springfield"))
    monkeypatch.setattr(fj, "http_text", lambda url: cards if "/search?" in url else AD)
    jobs = fj.linkedin(cfg, {"ids": {"3"}, "posts": []}, 1)
    assert [j["id"] for j in jobs] == ["1"]
    assert "Level: Mid" in jobs[0]["description"] and "The body" in jobs[0]["description"]


def test_linkedin_stops_at_the_ad_limit(monkeypatch, cfg):
    cfg["linkedin"]["max_ads"] = 1
    cards = "".join(CARD.format(id=i, title=f"Engineer {i}", place="Springfield") for i in range(3))
    monkeypatch.setattr(fj, "http_text", lambda url: cards if "/search?" in url else "")
    [j] = fj.linkedin(cfg, NOTHING_SEEN, 3)
    assert j["needs_fetch"]


def test_linkedin_block_is_reported_as_partial(monkeypatch, cfg):
    def blocked(url):
        raise http_error(429)

    monkeypatch.setattr(fj, "http_text", blocked)
    assert fj.linkedin(cfg, NOTHING_SEEN, 3) == []
    assert fj.NOTES["linkedin"].startswith("partial")


# ---------- unread ads ----------

def unread(url="https://example.com/ad", source="workday"):
    return fj.job(source, "Acme", 1, "Engineer", "Springfield", fj.TODAY, url, "", "x")


def test_refetch_fills_in_the_body(monkeypatch):
    j = unread()
    fj.WORKDAY_API[j["url"]] = "https://example.com/api"
    monkeypatch.setattr(fj, "http", lambda url, tries: {"jobPostingInfo": {"jobDescription": "Body"}})
    assert fj.refetch_unread([j]) == {"retry": 1, "playwright": 0, "unread": 0}
    assert j["description"] == "Body"


def test_refetch_counts_what_is_still_unread(monkeypatch):
    first, second = unread(), unread("https://example.com/no-api")
    fj.WORKDAY_API[first["url"]] = "https://example.com/api"

    def fail(url, tries):
        raise RuntimeError("HTTP 429")

    monkeypatch.setattr(fj, "http", fail)
    monkeypatch.setattr(fj, "playwright_fetch", lambda todo: 0)
    assert fj.refetch_unread([first, second])["unread"] == 2


def test_refetch_never_opens_linkedin(monkeypatch):
    monkeypatch.setattr(fj, "playwright_fetch", lambda todo: pytest.fail("LinkedIn must not be opened"))
    assert fj.refetch_unread([unread(source="linkedin")])["unread"] == 0


def fake_playwright(monkeypatch, body, goto_error=None, launch_error=None):
    class PWTimeout(Exception):
        pass

    class Page:
        def goto(self, *a, **k):
            if goto_error:
                raise goto_error

        def wait_for_selector(self, sel, timeout):
            if sel == fj.PW_SELECTORS[0]:
                raise PWTimeout()

        def inner_text(self, sel):
            return body

    class Browser:
        def new_page(self, **k):
            return Page()

        def close(self):
            pass

    class Manager:
        def __enter__(self):
            def launch(headless):
                if launch_error:
                    raise launch_error
                return Browser()
            return types.SimpleNamespace(chromium=types.SimpleNamespace(launch=launch))

        def __exit__(self, *a):
            return False

    api = types.ModuleType("playwright.sync_api")
    api.sync_playwright, api.TimeoutError = Manager, PWTimeout
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", api)


def test_playwright_reads_the_page(monkeypatch):
    fake_playwright(monkeypatch, "Long body. " * 50)
    j = unread()
    assert fj.playwright_fetch([j]) == 1
    assert j["fetched_by"] == "playwright" and not j["needs_fetch"]


def test_playwright_leaves_a_bot_check_alone(monkeypatch):
    fake_playwright(monkeypatch, "Security check. " * 50)
    j = unread()
    assert fj.playwright_fetch([j]) == 0
    assert j["needs_fetch"] and "bot check" in fj.NOTES["playwright"]


def test_playwright_errors_are_noted(monkeypatch):
    fake_playwright(monkeypatch, "", goto_error=ValueError("x"))
    assert fj.playwright_fetch([unread()]) == 0
    assert "ValueError" in fj.NOTES["playwright"]
    fake_playwright(monkeypatch, "", launch_error=OSError("no browser"))
    fj.playwright_fetch([unread()])
    assert fj.NOTES["playwright"].startswith("FAILED OSError")


def test_playwright_missing(monkeypatch):
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    assert fj.playwright_fetch([unread()]) == 0
    assert fj.NOTES["playwright"] == "not installed"


# ---------- duplicates ----------

def seen_file(tmp_path, keys=()):
    p = tmp_path / "seen.json"
    p.write_text(json.dumps({"keys": list(keys)}))
    return p


@pytest.mark.parametrize("old,new,dupe", [
    ("acme|platform-engineer|42", "other|other|42", True),                      # same posting id
    ("acme|platform-engineer|42", "acme-ltd|platform-engineer|4400000001", True),  # one job on two boards
    ("acme|platform-engineer|4400000001", "acme|platform-engineer|4400000002", True),  # LinkedIn repeats an ad
    ("acme|platform-engineer", "acme|platform-engineer|9", True),               # the seen row has no id
    ("the-acme-shop|engineer|42", "acme-shop|engineer|4400000001", True),
    ("acme|platform-engineer|8300001", "acme|platform-engineer|8300002", False),  # two teams on one board
    ("acme|platform-engineer|r9999", "acme|platform-engineer|r10000", False),   # the ids of a board get longer
    ("acme|platform-engineer|r-12", "acme|platform-engineer|r-12-1", True),     # Workday's two forms of one id
    ("acme-inc|platform-engineer|42", "acme-ltd|platform-engineer|4400000001", True),
    ("acme-corp|platform-engineer|42", "acme-corporation|platform-engineer|4400000001", True),
    ("the-acme-company|platform-engineer|42", "acme-co-limited|platform-engineer|4400000001", True),
    ("acme-corp|platform-engineer|42", "acmeco|platform-engineer|4400000001", False),
    ("acme|platform-engineer|42", "acme|platform-engineer-payments|4400000001", False),
    ("acme|platform-engineer-payments|42", "acme|platform-engineer|4400000001", False),
    ("acme|platform-engineer|42", "globex|platform-engineer|4400000001", False),
    ("new-york-shop|engineer|42", "new-relish|engineer|4400000001", False),     # only the first word is the same
    ("the-acme-shop|engineer|42", "the-globex-shop|engineer|4400000001", False),
    ("acme|engineer|42", "acmeshop|engineer|4400000001", False),
])
def test_is_seen(tmp_path, old, new, dupe):
    seen = fj.load_seen(seen_file(tmp_path, [old]))
    assert fj.is_seen({"key": new}, seen) is dupe


def test_load_seen_without_a_file(tmp_path):
    assert fj.load_seen(tmp_path / "missing.json") == NOTHING_SEEN


# ---------- main ----------

def run(monkeypatch, tmp_path, cfg, *args):
    (tmp_path / "sources.json").write_text(json.dumps(cfg))
    monkeypatch.setattr(fj, "HOME", tmp_path)
    monkeypatch.setattr(sys, "argv", ["fetch_jobs.py", *map(str, args)])
    fj.main()


def test_main_drops_seen_and_old_ads(monkeypatch, tmp_path, cfg):
    def ad(i, posted):
        return fj.job("greenhouse", "Acme", i, f"Engineer {i}", "Springfield", posted, f"u{i}", "Body", "Greenhouse")

    monkeypatch.setattr(fj, "greenhouse", lambda s, n, c: [
        ad(1, fj.TODAY), ad(2, fj.TODAY), ad(3, fj.TODAY - dt.timedelta(days=9)), ad(4, fj.TODAY)])
    out = tmp_path / "state" / "out.json"
    run(monkeypatch, tmp_path, cfg, "--sources", "greenhouse", "--seen", seen_file(tmp_path, ["acme|engineer-1|1"]),
        "--out", out, "--limit", 1)
    s = json.loads(out.read_text())["summary"]
    assert (s["already_seen"], s["too_old"], s["over_limit"], s["new"]) == (1, 1, 1, 1)
    assert (tmp_path / "triage" / "logs" / f"fetch-{TODAY}.json").exists()


def test_main_names_failed_sources_and_retries_workday(monkeypatch, tmp_path, cfg):
    cfg["workday"] = [WD, {**WD, "tenant": "globex"}, {**WD, "tenant": "initech"}]
    tries = {}

    def fake_workday(w, c, seen, days):
        n = tries[w["tenant"]] = tries.get(w["tenant"], 0) + 1
        if w["tenant"] == "globex" or (w["tenant"] == "acme" and n == 1):
            raise RuntimeError("HTTP 429")
        return []

    def broken(c):
        raise RuntimeError("HTTP 500")

    def partial(c, seen, days):
        fj.NOTES["linkedin"] = "partial: blocked"
        return []

    monkeypatch.setattr(fj, "workday", fake_workday)
    monkeypatch.setattr(fj, "greenhouse", lambda s, n, c: [])
    monkeypatch.setattr(fj, "amazon", broken)
    monkeypatch.setattr(fj, "linkedin", partial)
    out = tmp_path / "out.json"
    run(monkeypatch, tmp_path, cfg, "--seen", seen_file(tmp_path), "--out", out)
    s = json.loads(out.read_text())["summary"]
    assert s["failed_sources"] == ["amazon", "linkedin", "workday:globex"]
    assert s["sources"]["workday:acme"] == "ok 0 (on retry)"
    assert tries == {"acme": 2, "globex": 2, "initech": 1}


def test_main_works_with_one_source_only(monkeypatch, tmp_path, cfg):
    """A source that is not in sources.json is off. It is not a failure."""
    only = {k: cfg[k] for k in ("title_keep", "title_drop", "location_keep", "greenhouse")}
    monkeypatch.setattr(fj, "greenhouse", lambda s, n, c: [])
    out = tmp_path / "out.json"
    run(monkeypatch, tmp_path, only, "--seen", seen_file(tmp_path), "--out", out)
    s = json.loads(out.read_text())["summary"]
    assert s["sources"] == {"greenhouse:acme": "ok 0"} and s["failed_sources"] == []


def test_main_reports_a_browser_problem(monkeypatch, tmp_path, cfg):
    monkeypatch.setattr(fj, "greenhouse", lambda s, n, c: [unread(source="greenhouse")])
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    out = tmp_path / "out.json"
    run(monkeypatch, tmp_path, cfg, "--sources", "greenhouse", "--seen", seen_file(tmp_path), "--out", out)
    s = json.loads(out.read_text())["summary"]
    assert s["sources"]["playwright"] == "not installed" and s["refetch"]["unread"] == 1


def test_main_needs_a_fresh_seen_file(monkeypatch, tmp_path, cfg):
    with pytest.raises(SystemExit, match="--seen file missing"):
        run(monkeypatch, tmp_path, cfg)
    old = seen_file(tmp_path)
    os.utime(old, (time.time() - 3600,) * 2)
    with pytest.raises(SystemExit, match="older than 30 minutes"):
        run(monkeypatch, tmp_path, cfg, "--seen", old)


def test_main_rejects_an_unknown_source(monkeypatch, tmp_path, cfg):
    with pytest.raises(SystemExit, match="unknown source"):
        run(monkeypatch, tmp_path, cfg, "--sources", "monster")


def test_recheck_marks_duplicates(monkeypatch, tmp_path, cfg, capsys):
    ads = tmp_path / "candidates.json"
    ads.write_text(json.dumps({"jobs": [{"key": "acme|engineer|1"}, {"key": "globex|engineer|2"},
                                        {"key": "globex|engineer|2"}]}))
    run(monkeypatch, tmp_path, cfg, "--seen", seen_file(tmp_path, ["acme|engineer|1"]), "--recheck", ads)
    assert [line.split()[0] for line in capsys.readouterr().out.splitlines()] == ["DUPLICATE", "NEW", "DUPLICATE"]
