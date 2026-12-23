#!/usr/bin/env python3
"""Post UAPdate news briefs to X (Twitter).

    python3 social/x_post.py            # post (or, in dry_run mode, write drafts)
    python3 social/x_post.py --preview  # print what would be posted, touch nothing

Run from the repo root. Only briefs the morning check passed (listed under "ok" in
newsletter/review.json) are considered, newest first, from the last `max_age_days` days.
social/config.json sets:
  "mode": "dry_run" writes the posts to social/drafts.json and posts nothing;
          "live" posts them to X.
  "max_per_day": the most posts in one UTC day.
  "hashtags": added to the end of each post.
social/state.json remembers every brief already posted, so nothing goes out twice.

Each post is the brief's headline (our own words), an unverified label, and a link to the
brief's page on UAPdate. A news item may carry its own post text in an optional "xp" field;
the label and link are still added to it.

Live mode needs four repository secrets from the X Developer Console (OAuth 1.0a, app set
to Read and write): X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_TOKEN_SECRET.
Standard library only.
"""
import base64, datetime, hashlib, hmac, json, os, secrets, sys, time, urllib.error, urllib.request
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "social")
CFG_PATH, STATE_PATH, DRAFTS_PATH = (os.path.join(HERE, f) for f in ("config.json", "state.json", "drafts.json"))
REVIEW_PATH = os.path.join(ROOT, "newsletter", "review.json")
NEWS_PATH = os.path.join(ROOT, "data", "news.json")
_SITE_CFG = json.load(open(os.path.join(ROOT, "site.json"), encoding="utf-8"))
SITE = f"https://{_SITE_CFG['domain']}" if _SITE_CFG.get("domain") else _SITE_CFG["github_pages"]
API = "https://api.x.com/2/tweets"
LIMIT, URL_LEN = 280, 23  # X counts every link as 23 characters

# The label depends on what kind of story it is; every post carries one.
LABELS = {"sightings": "Unverified report.", "claims": "Unverified claim."}
DEFAULT_LABEL = "Any UAP claims in it are unverified."


def load(path, default):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else default


def save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False); f.write("\n")


def compose(item, hashtags=""):
    """The post text for one brief, kept within X's 280 characters."""
    url = f"{SITE}/news/{quote(item['id'])}/"
    label = LABELS.get(item.get("k"), DEFAULT_LABEL)
    tail = f"\n\n{label} Our brief, with sources: {url}" + (f"\n\n{hashtags}" if hashtags else "")
    tail_len = len(tail) - len(url) + URL_LEN
    lead = (item.get("xp") or item["h"]).strip()
    if lead[-1:] not in ".!?\"'”":
        lead += "."
    room = LIMIT - tail_len
    if len(lead) > room:
        lead = lead[:room - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return lead + tail


def pick(news, approved, posted, today, max_age):
    since = (today - datetime.timedelta(days=max_age)).isoformat()
    return sorted((n for n in news if n["id"] in approved and n["id"] not in posted and n["d"] >= since),
                  key=lambda n: n["d"], reverse=True)


# ---------- X API (OAuth 1.0a user context) ----------

def _pct(s):
    return quote(str(s), safe="~")


def oauth_header(method, url, keys):
    params = {"oauth_consumer_key": keys["X_API_KEY"], "oauth_nonce": secrets.token_hex(16),
              "oauth_signature_method": "HMAC-SHA1", "oauth_timestamp": str(int(time.time())),
              "oauth_token": keys["X_ACCESS_TOKEN"], "oauth_version": "1.0"}
    # A JSON body is not part of the signature; only the oauth_ parameters are.
    base = "&".join([method, _pct(url), _pct("&".join(f"{_pct(k)}={_pct(v)}" for k, v in sorted(params.items())))])
    signing_key = f"{_pct(keys['X_API_SECRET'])}&{_pct(keys['X_ACCESS_TOKEN_SECRET'])}"
    params["oauth_signature"] = base64.b64encode(hmac.new(signing_key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    return "OAuth " + ", ".join(f'{_pct(k)}="{_pct(v)}"' for k, v in sorted(params.items()))


def post(text, keys):
    req = urllib.request.Request(API, method="POST", data=json.dumps({"text": text}).encode())
    req.add_header("Authorization", oauth_header("POST", API, keys))
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())["data"]["id"]
    except urllib.error.HTTPError as err:
        sys.exit(f"X API post failed: {err.code} {err.read().decode(errors='replace')[:500]}")


def main():
    preview = "--preview" in sys.argv[1:]
    cfg = load(CFG_PATH, {})
    state = load(STATE_PATH, {"posted": []})
    now = datetime.datetime.now(datetime.timezone.utc)
    today = now.date()
    approved = set(load(REVIEW_PATH, {}).get("ok", []))
    posted_ids = {p["id"] for p in state["posted"]}
    items = pick(load(NEWS_PATH, []), approved, posted_ids, today, cfg.get("max_age_days", 3))
    used = sum(1 for p in state["posted"] if p["at"][:10] == today.isoformat())
    room = max(0, cfg.get("max_per_day", 3) - used)
    if len(items) > room:
        print(f"Daily cap: {used} posted today, holding back {len(items) - room} for a later run.")
    items = items[:room]
    if not items:
        print("Nothing new to post."); return
    posts = [(n, compose(n, cfg.get("hashtags", ""))) for n in items]
    mode = cfg.get("mode", "dry_run")
    if preview or mode != "live":
        for n, text in posts:
            print(f"--- {n['id']}\n{text}\n")
        if not preview:
            drafts = load(DRAFTS_PATH, {"drafts": []})
            have = {d["id"] for d in drafts["drafts"]}
            drafts["drafts"] = (drafts["drafts"] + [{"id": n["id"], "at": now.isoformat(timespec="seconds"), "text": t}
                                                   for n, t in posts if n["id"] not in have])[-100:]
            save(DRAFTS_PATH, drafts)
            print(f"Dry run: wrote {len(posts)} draft(s) to social/drafts.json; nothing was posted.")
        return

    keys = {k: os.environ.get(k, "").strip() for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET")}
    missing = [k for k, v in keys.items() if not v]
    if missing:
        sys.exit(f"Missing repository secrets: {', '.join(missing)}")
    for n, text in posts:
        tid = post(text, keys)
        state["posted"].append({"id": n["id"], "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "x": tid})
        state["posted"] = state["posted"][-500:]
        save(STATE_PATH, state)  # saved after each post, so a later failure can't cause a repeat
        print(f"Posted {n['id']}: https://x.com/i/web/status/{tid}")


if __name__ == "__main__":
    main()
