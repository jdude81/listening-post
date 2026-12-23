#!/usr/bin/env python3
"""Post the day's checked social draft (social/queue.json) to Bluesky, with a link card.

    python3 social/bsky_post.py            # check and post (or, outside live mode, only check)
    python3 social/bsky_post.py --preview  # print what would happen, touch nothing

Run from the repo root, after social/generate.py. Posting to Bluesky is free. The post is the
draft's words plus hashtags, with a preview card for the linked uapdate.com page that uses the
draft's picture. post_common.check() runs first; at most "max_per_day" posts (default 1) per
Eastern-time day.

social/config.json, block "bluesky":
  "mode": "off" | "dry_run" (check and record in social/bsky_state.json, post nothing) | "live".
  "max_per_day": the most posts per day.
  "hashtags": added at the end, made clickable (default "#UAP #UFO").

Live mode needs two repository secrets: BLUESKY_HANDLE (e.g. uapdate.bsky.social, or uapdate.com
once the domain is set as the handle) and BLUESKY_APP_PASSWORD (Bluesky > Settings > Privacy
and security > App passwords; never the account password). Standard library only.
"""
import datetime, html, json, os, re, sys, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from post_common import HERE, ROOT, check, config, load, next_draft, now_et, page_file, record, split  # noqa: E402

STATE_PATH = os.path.join(HERE, "bsky_state.json")
PDS = "https://bsky.social/xrpc"
LIMIT = 300  # Bluesky counts graphemes; our plain text makes characters a fair stand-in


def bsky_text(draft_text, hashtags):
    lead, _ = split(draft_text)
    tail = f"\n\n{hashtags}" if hashtags else ""
    room = LIMIT - len(tail)
    if len(lead) > room:
        lead = lead[:room - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return lead + tail


def facets(text):
    """Make each #hashtag clickable (Bluesky needs byte offsets for that)."""
    out = []
    for m in re.finditer(r"(?<!\S)#([A-Za-z][A-Za-z0-9_]*)", text):
        start = len(text[:m.start()].encode())
        out.append({"index": {"byteStart": start, "byteEnd": start + len(m.group(0).encode())},
                    "features": [{"$type": "app.bsky.richtext.facet#tag", "tag": m.group(1)}]})
    return out


def page_meta(link):
    """The linked page's title and description, as its own HTML gives them."""
    src = open(page_file(link), encoding="utf-8").read()
    t = re.search(r"<title>(.*?)</title>", src, re.S)
    dsc = re.search(r'<meta name="description" content="([^"]*)"', src)
    title = html.unescape(t.group(1)).rsplit(" | ", 1)[0].strip() if t else "UAPdate"
    return title, html.unescape(dsc.group(1)).strip() if dsc else ""


def _call(method, body, token=None, ctype="application/json"):
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(f"{PDS}/{method}", data=data, method="POST")
    req.add_header("Content-Type", ctype)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as err:
        raise RuntimeError(f"{method}: {err.code} {err.read().decode(errors='replace')[:500]}") from None


def post(text, link, card, session):
    title, desc = page_meta(link)
    thumb = _call("com.atproto.repo.uploadBlob", open(os.path.join(ROOT, card), "rb").read(), session["accessJwt"], "image/png")["blob"]
    record_ = {"$type": "app.bsky.feed.post", "text": text, "langs": ["en"],
               "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
               "facets": facets(text),
               "embed": {"$type": "app.bsky.embed.external", "external": {"uri": link, "title": title, "description": desc[:300], "thumb": thumb}}}
    res = _call("com.atproto.repo.createRecord", {"repo": session["did"], "collection": "app.bsky.feed.post", "record": record_},
                session["accessJwt"])
    return res["uri"]


def main():
    preview = "--preview" in sys.argv[1:]
    cfg = config("bluesky")
    mode = cfg.get("mode", "off")
    if mode == "off" and not preview:
        print("Bluesky posting is off (social/config.json)."); return
    state = load(STATE_PATH, {"posted": [], "skipped": [], "errors": []})
    state.setdefault("errors", [])
    now = now_et(); today = now.date().isoformat(); stamp = now.isoformat(timespec="seconds")
    used = sum(1 for p in state["posted"] if p["day"] == today)
    if used >= cfg.get("max_per_day", 1):
        print(f"Already posted {used} today."); return
    d = next_draft(state)
    if not d:
        print("No new draft to post."); return
    text = bsky_text(d["text"], cfg.get("hashtags", "#UAP #UFO"))
    _, link = split(d["text"])
    why = check(d, text, LIMIT, link_required=True)
    print(f"--- {d['id']} ({d['kind']})\n{text}\n[link card: {link} | picture: {d.get('card') or 'none'}]")
    if why:
        print("Held back: " + "; ".join(why))
        if not preview:
            record(state, STATE_PATH, "skipped", {"id": d["id"], "day": today, "at": stamp, "why": why})
        return
    print("Check passed.")
    if preview:
        return
    if mode != "live":
        record(state, STATE_PATH, "skipped", {"id": d["id"], "day": today, "at": stamp, "why": ["dry run: passed, not posted"]})
        print("Dry run: nothing was posted."); return

    handle = os.environ.get("BLUESKY_HANDLE", "").strip().lstrip("@")
    pw = os.environ.get("BLUESKY_APP_PASSWORD", "").strip()
    if not (handle and pw):
        sys.exit("Missing repository secrets: BLUESKY_HANDLE and BLUESKY_APP_PASSWORD")
    try:
        session = _call("com.atproto.server.createSession", {"identifier": handle, "password": pw})
        uri = post(text, link, d["card"], session)
    except RuntimeError as err:
        # kept in the state file too, since the workflow log is not always at hand
        record(state, STATE_PATH, "errors", {"id": d["id"], "at": stamp, "error": str(err)[:300]}, cap=50)
        sys.exit(f"Bluesky post failed: {err}")
    record(state, STATE_PATH, "posted", {"id": d["id"], "day": today, "at": stamp, "uri": uri})
    print(f"Posted: https://bsky.app/profile/{handle}/post/{uri.rsplit('/', 1)[-1]}")


if __name__ == "__main__":
    main()
