#!/usr/bin/env python3
"""Post the day's drafted social post (social/queue.json) to X, after an automatic check.

    python3 social/x_post.py            # check and post (or, outside live mode, only check)
    python3 social/x_post.py --preview  # print what would happen, touch nothing

Run from the repo root, after social/generate.py. It takes the newest draft from the last two
days that hasn't gone out, runs check() on it, and posts it with its picture. At most
"max_per_day" posts (default 1) per Eastern-time day.

social/config.json, block "x":
  "mode": "off"      does nothing;
          "dry_run"  checks the draft and records the result in social/x_state.json, posts nothing;
          "live"     checks and posts.
  "max_per_day": the most posts per day.
social/x_state.json remembers every draft posted or skipped, so nothing goes out twice.

Live mode needs four repository secrets from the X Developer Console (an app with Read and
write permission, set before generating the access token): X_API_KEY, X_API_SECRET,
X_ACCESS_TOKEN, X_ACCESS_TOKEN_SECRET. X bills per request from prepaid credits: about $0.20
for a post with a link (docs.x.com pricing, checked Dec 23 2026). Standard library only.
"""
import base64, datetime, hashlib, hmac, json, os, re, secrets, sys, time, urllib.error, urllib.request, uuid
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "social")
CFG_PATH, STATE_PATH, QUEUE_PATH = (os.path.join(HERE, f) for f in ("config.json", "x_state.json", "queue.json"))
_SITE_CFG = json.load(open(os.path.join(ROOT, "site.json"), encoding="utf-8"))
SITE = f"https://{_SITE_CFG['domain']}" if _SITE_CFG.get("domain") else _SITE_CFG["github_pages"]
TWEETS, MEDIA = "https://api.x.com/2/tweets", "https://api.x.com/2/media/upload"
LIMIT, URL_LEN = 280, 23  # X counts every link as 23 characters
MAX_AGE_DAYS = 2
# Words that state a claim as settled fact or hype it; a draft containing one is held back.
BANNED = re.compile(r"\b(confirm(s|ed)?|proof|proves?|proven|undeniable|definitive(ly)?|bombshell|breaking|shocking|100%)\b|!", re.I)


def load(path, default):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else default


def save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False); f.write("\n")


def x_length(text):
    return len(re.sub(r"https?://\S+", "x" * URL_LEN, text))


def check(post):
    """Reasons this draft must not go out; an empty list means it passes."""
    why = []
    text = post.get("text", "")
    if not text.strip():
        return ["empty text"]
    if x_length(text) > LIMIT:
        why.append(f"too long for X ({x_length(text)} of {LIMIT} characters)")
    urls = re.findall(r"https?://\S+", text)
    if len(urls) != 1:
        why.append(f"needs exactly one link, has {len(urls)}")
    for u in urls:
        if not u.startswith(SITE + "/"):
            why.append(f"links outside the site: {u}")
            continue
        page = os.path.join(ROOT, urlparse(u).path.lstrip("/"), "index.html")
        if not os.path.exists(page):
            why.append(f"linked page is not on the site: {urlparse(u).path}")
    m = BANNED.search(text)
    if m:
        why.append(f"states a claim too strongly or hypes it ({m.group(0)!r})")
    if post.get("kind") == "receipts":
        rid = post["id"].removeprefix("receipts-")
        rv = load(os.path.join(ROOT, "newsletter", "review.json"), {})
        if rid not in rv.get("ok", []) or rid in rv.get("held", []):
            why.append("the news brief is no longer passed by the morning check")
    card = post.get("card")
    if card:
        p = os.path.join(ROOT, card)
        if not os.path.exists(p):
            why.append(f"picture is missing: {card}")
        elif os.path.getsize(p) > 5_000_000:
            why.append("picture is over X's 5 MB limit")
    return why


# ---------- X API (OAuth 1.0a user context) ----------

def _pct(s):
    return quote(str(s), safe="~")


def oauth_header(method, url, keys):
    params = {"oauth_consumer_key": keys["X_API_KEY"], "oauth_nonce": secrets.token_hex(16),
              "oauth_signature_method": "HMAC-SHA1", "oauth_timestamp": str(int(time.time())),
              "oauth_token": keys["X_ACCESS_TOKEN"], "oauth_version": "1.0"}
    # JSON and multipart bodies are not part of the signature; only the oauth_ parameters are.
    base = "&".join([method, _pct(url), _pct("&".join(f"{_pct(k)}={_pct(v)}" for k, v in sorted(params.items())))])
    signing_key = f"{_pct(keys['X_API_SECRET'])}&{_pct(keys['X_ACCESS_TOKEN_SECRET'])}"
    params["oauth_signature"] = base64.b64encode(hmac.new(signing_key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    return "OAuth " + ", ".join(f'{_pct(k)}="{_pct(v)}"' for k, v in sorted(params.items()))


def _send(url, body, ctype, keys):
    req = urllib.request.Request(url, method="POST", data=body)
    req.add_header("Authorization", oauth_header("POST", url, keys))
    req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as err:
        raise RuntimeError(f"{err.code} {err.read().decode(errors='replace')[:500]}") from None


def upload_picture(path, keys):
    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"media_category\"\r\n\r\ntweet_image\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"media\"; filename=\"card.png\"\r\nContent-Type: image/png\r\n\r\n").encode()
    body += open(path, "rb").read() + f"\r\n--{b}--\r\n".encode()
    return _send(MEDIA, body, f"multipart/form-data; boundary={b}", keys)["data"]["id"]


def post(text, keys, media_id=None):
    payload = {"text": text}
    if media_id:
        payload["media"] = {"media_ids": [media_id]}
    return _send(TWEETS, json.dumps(payload).encode(), "application/json", keys)["data"]["id"]


def main():
    preview = "--preview" in sys.argv[1:]
    cfg = load(CFG_PATH, {}).get("x", {})
    mode = cfg.get("mode", "off")
    if mode == "off" and not preview:
        print("X posting is off (social/config.json)."); return
    state = load(STATE_PATH, {"posted": [], "skipped": []})
    now = datetime.datetime.now(ZoneInfo("America/New_York"))
    today = now.date().isoformat()
    used = sum(1 for p in state["posted"] if p["day"] == today)
    if used >= cfg.get("max_per_day", 1):
        print(f"Already posted {used} today."); return
    seen = {p["id"] for p in state["posted"] + state["skipped"]}
    since = (now.date() - datetime.timedelta(days=MAX_AGE_DAYS)).isoformat()
    drafts = [p for p in load(QUEUE_PATH, {"posts": []})["posts"] if p["id"] not in seen and p["at"] >= since]
    if not drafts:
        print("No new draft to post."); return
    d = drafts[-1]
    why = check(d)
    print(f"--- {d['id']} ({d['kind']})\n{d['text']}\n[picture: {d.get('card') or 'none'}]")
    stamp = now.isoformat(timespec="seconds")
    if why:
        print("Held back: " + "; ".join(why))
        if not preview:
            state["skipped"] = (state["skipped"] + [{"id": d["id"], "day": today, "at": stamp, "why": why}])[-300:]
            save(STATE_PATH, state)
        return
    print("Check passed.")
    if preview:
        return
    if mode != "live":
        state["skipped"] = (state["skipped"] + [{"id": d["id"], "day": today, "at": stamp, "why": ["dry run: passed, not posted"]}])[-300:]
        save(STATE_PATH, state)
        print("Dry run: nothing was posted."); return

    keys = {k: os.environ.get(k, "").strip() for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET")}
    missing = [k for k, v in keys.items() if not v]
    if missing:
        sys.exit(f"Missing repository secrets: {', '.join(missing)}")
    media_id = None
    if d.get("card"):
        try:
            media_id = upload_picture(os.path.join(ROOT, d["card"]), keys)
        except RuntimeError as err:
            print(f"Picture upload failed, posting without it: {err}")
    try:
        tid = post(d["text"], keys, media_id)
    except RuntimeError as err:
        sys.exit(f"X post failed: {err}")
    state["posted"] = (state["posted"] + [{"id": d["id"], "day": today, "at": stamp, "x": tid}])[-500:]
    save(STATE_PATH, state)
    print(f"Posted: https://x.com/i/web/status/{tid}")


if __name__ == "__main__":
    main()
