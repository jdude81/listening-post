#!/usr/bin/env python3
"""Send UAPdate's emails through Buttondown.

    python3 newsletter/newsletter.py daily     # new news briefs since the last email
    python3 newsletter/newsletter.py weekly    # podcast episodes from the past 7 days
    python3 newsletter/newsletter.py daily --preview   # print the email, touch nothing

Run from the repo root. Needs BUTTONDOWN_API_KEY in the environment (except --preview).
newsletter/config.json sets the mode: "draft" puts each email in Buttondown's drafts and
sends nothing; "send" sends it to subscribers. With "require_review": true the daily email
includes only briefs listed under "ok" in newsletter/review.json, which the morning check
scheduled task writes after checking each brief against NEWS_GUIDE.md. newsletter/state.json remembers what has
already gone out, so nothing is sent twice. Standard library only.
"""
import json, os, sys, datetime, urllib.request, urllib.error
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG_PATH = os.path.join(ROOT, "newsletter", "config.json")
STATE_PATH = os.path.join(ROOT, "newsletter", "state.json")
API = "https://api.buttondown.com/v1"
REVIEW_PATH = os.path.join(ROOT, "newsletter", "review.json")
_SITE_CFG = json.load(open(os.path.join(ROOT, "site.json"), encoding="utf-8"))
SITE = f"https://{_SITE_CFG['domain']}" if _SITE_CFG.get("domain") else _SITE_CFG["github_pages"]
SHOWS = {"area52": "Area52", "aa": "American Alchemy", "ted": "Third Eye Drops", "weap": "Weaponized", "rc": "Reality Check", "tup": "That UFO Podcast", "sits": "Somewhere in the Skies"}
FOOTER = ("UAPdate is independent. Briefs and summaries are our own words and do not imply sponsorship or "
          "endorsement by any show. Claims are the speakers' own and are unverified unless we say otherwise; "
          "follow the source links for the originals.")


def load(path, default):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else default


def fd(d):
    x = datetime.date.fromisoformat(d); return f"{x:%b} {x.day}"


def mins(m): return f"{m // 60}h {m % 60}m" if m >= 60 else f"{m}m"


# ---------- building the emails ----------

def daily_email(news, sent, today, approved=None):
    """News briefs not yet emailed, from the last 3 days (so a first run doesn't dump the archive).
    With `approved` (a set of ids), only briefs the morning check passed go out."""
    since = (today - datetime.timedelta(days=3)).isoformat()
    items = sorted((n for n in news if n["id"] not in sent and n["d"] >= since), key=lambda n: n["d"], reverse=True)
    if approved is not None:
        waiting = [n["id"] for n in items if n["id"] not in approved]
        if waiting:
            print(f"Not yet passed by the morning check, held back: {', '.join(waiting)}")
        items = [n for n in items if n["id"] in approved]
    if not items:
        return None, []
    lines = [f"Today's UFO and UAP news in plain language: {len(items)} {'story' if len(items) == 1 else 'stories'}, "
             f"each with its source.", ""]
    for n in items:
        srcs = " · ".join(f"[{s['n']}]({s['u']})" for s in n["src"])
        lines += [f"## {n['h']}", "", f"*{fd(n['d'])}*", "", n["x"], "",
                  f"Source: {srcs} · [On UAPdate]({SITE}/news/{quote(n['id'])}/)", ""]
    lines += ["---", "", f"[All news on UAPdate]({SITE}/news/)", "", f"*{FOOTER}*"]
    head = items[0]["h"]
    subject = f"UAPdate: {head}" if len(items) == 1 else f"UAPdate: {head}, and {len(items) - 1} more"
    return (subject, "\n".join(lines)), [n["id"] for n in items]


def weekly_email(episodes, sent, today):
    """Episodes from the past 7 days not yet emailed, newest first."""
    since = (today - datetime.timedelta(days=7)).isoformat()
    eps = sorted((e for e in episodes if e["s"] not in sent and e["d"] >= since), key=lambda e: e["d"], reverse=True)
    if not eps:
        return None, []
    lines = [f"This week on the UFO and UAP podcasts: {len(eps)} new "
             f"{'episode' if len(eps) == 1 else 'episodes'}, summarized so you can decide what's worth your time.", ""]
    for e in eps:
        show = SHOWS.get(e["sh"], e["sh"])
        lines += [f"## {e['h']}", "", f"*{show} · {fd(e['d'])} · {mins(e['m'])}*", "", e["dk"], ""]
        lines += [f"- {t}" for t in e.get("tk", [])[:4]]
        orig = f"https://www.youtube.com/watch?v={quote(e['yt'])}" if e.get("yt") else e.get("link")
        links = f"[Full summary]({SITE}/episodes/{e['s']}/)" + (f" · [Watch or listen]({orig})" if orig else "")
        lines += ["", links, ""]
    lines += ["---", "", f"[All episodes on UAPdate]({SITE}/podcasts/)", "", f"*{FOOTER}*"]
    subject = f"UAPdate weekly: {len(eps)} new podcast {'episode' if len(eps) == 1 else 'episodes'}, {fd(eps[-1]['d'])} to {fd(eps[0]['d'])}"
    return (subject, "\n".join(lines)), [e["s"] for e in eps]


# ---------- Buttondown ----------

def call(method, path, key, body=None, live=False):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Authorization", f"Token {key}")
    req.add_header("Content-Type", "application/json")
    req.add_header("X-API-Version", "2026-04-01")
    if live:
        req.add_header("X-Buttondown-Live-Dangerously", "true")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as err:
        sys.exit(f"Buttondown {method} {path} failed: {err.code} {err.read().decode(errors='replace')[:500]}")


def tag_id(key, name):
    """The id of the subscriber tag `name`, creating the tag if it doesn't exist yet."""
    page = call("GET", "/tags", key)
    for t in page.get("results", []):
        if t.get("name") == name:
            return t["id"]
    return call("POST", "/tags", key, {"name": name, "color": "#5326c9"})["id"]


def main():
    args = sys.argv[1:]
    kind = args[0] if args else ""
    if kind not in ("daily", "weekly"):
        sys.exit("usage: newsletter.py daily|weekly [--preview]")
    preview = "--preview" in args
    cfg = load(CFG_PATH, {})
    state = load(STATE_PATH, {"daily": [], "weekly": []})
    today = datetime.datetime.now(datetime.timezone.utc).date()
    if kind == "daily":
        approved = None
        if cfg.get("require_review"):  # the morning check lists the briefs it passed in newsletter/review.json
            approved = set(load(REVIEW_PATH, {}).get("ok", []))
        email, ids = daily_email(load(os.path.join(ROOT, "data/news.json"), []), set(state["daily"]), today, approved)
    else:
        email, ids = weekly_email(load(os.path.join(ROOT, "data/episodes.json"), []), set(state["weekly"]), today)
    if not email:
        print(f"No new items for the {kind} email; nothing to do."); return
    subject, body = email
    if preview:
        print(subject, "\n", body, sep="\n"); return

    key = os.environ.get("BUTTONDOWN_API_KEY", "").strip()
    if not key:
        sys.exit("BUTTONDOWN_API_KEY is not set. Add it as a repository secret.")
    mode = cfg.get("mode", "draft")
    send = mode == "send"
    payload = {"subject": subject, "body": body, "status": "about_to_send" if send else "draft"}
    tag = cfg.get(f"{kind}_tag")
    if tag:  # send only to subscribers who chose this email on the signup form
        payload["filters"] = {"filters": [{"field": "subscriber.tags", "operator": "contains", "value": tag_id(key, tag)}],
                              "groups": [], "predicate": "and"}
    res = call("POST", "/emails", key, payload, live=send)
    print(f"{'Sent' if send else 'Drafted'} {kind} email {res.get('id', '')}: {subject} ({len(ids)} items)")

    state[kind] = (state[kind] + ids)[-500:]
    json.dump(state, open(STATE_PATH, "w", encoding="utf-8"), indent=1)
    open(STATE_PATH, "a").write("\n")


if __name__ == "__main__":
    main()
