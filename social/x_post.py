#!/usr/bin/env python3
"""Post the day's checked social draft (social/queue.json) to X, with its picture and no link.

    python3 social/x_post.py            # check and post (or, outside live mode, only check)
    python3 social/x_post.py --preview  # print what would happen, touch nothing

Run from the repo root, after social/generate.py. X bills about $0.015 for a post and $0.200
for a post with a link (docs.x.com pricing, checked Dec 23 2026), so X posts carry no link:
the picture and text tell the story, and the profile links to the site. The draft's link is
dropped and post_common.check() holds back any post whose text still has a web address in it,
since X would turn a bare "uapdate.com" into a billed link. At most "max_per_day" posts
(default 1) per Eastern-time day.

social/config.json, block "x":
  "mode": "off" | "dry_run" (check and record in social/x_state.json, post nothing) | "live".
  "max_per_day": the most posts per day.

Live mode needs four repository secrets from the X Developer Console (an app with Read and
write permission, set before generating the access token): X_API_KEY, X_API_SECRET,
X_ACCESS_TOKEN, X_ACCESS_TOKEN_SECRET. Standard library only.
"""
import base64, hashlib, hmac, json, os, secrets, sys, time, urllib.error, urllib.request, uuid
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from post_common import HERE, ROOT, check, config, load, next_draft, now_et, record, split  # noqa: E402

STATE_PATH = os.path.join(HERE, "x_state.json")
TWEETS, MEDIA = "https://api.x.com/2/tweets", "https://api.x.com/2/media/upload"
LIMIT = 280


TAILS = {"receipts": "What the documents say is in the picture. Sources: link in our bio.",
         "checkin": "Details in the picture. Link in our bio."}
TAIL = "Who said what is in the picture. Full timeline and sources: link in our bio."


def x_text(draft_text, kind=""):
    """The draft without its link. A closing sentence that pointed at the link ("...sourced:")
    is dropped, and the post points at the picture and the profile instead."""
    lead, _ = split(draft_text)
    if lead.endswith(":"):
        cut = max(lead.rfind(". "), lead.rfind("\n"))
        lead = lead[:cut + 1].rstrip() if cut > 0 else lead[:-1].rstrip() + "."
    tail = "\n\n" + TAILS.get(kind, TAIL)
    room = LIMIT - len(tail)
    if len(lead) > room:
        lead = lead[:room - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return lead + tail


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
    cfg = config("x")
    mode = cfg.get("mode", "off")
    if mode == "off" and not preview:
        print("X posting is off (social/config.json)."); return
    state = load(STATE_PATH, {"posted": [], "skipped": []})
    now = now_et(); today = now.date().isoformat(); stamp = now.isoformat(timespec="seconds")
    used = sum(1 for p in state["posted"] if p["day"] == today)
    if used >= cfg.get("max_per_day", 1):
        print(f"Already posted {used} today."); return
    d = next_draft(state)
    if not d:
        print("No new draft to post."); return
    text = x_text(d["text"], d.get("kind", ""))
    why = check(d, text, LIMIT, link_required=False)
    print(f"--- {d['id']} ({d['kind']})\n{text}\n[picture: {d.get('card') or 'none'}]")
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

    keys = {k: os.environ.get(k, "").strip() for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET")}
    missing = [k for k, v in keys.items() if not v]
    if missing:
        sys.exit(f"Missing repository secrets: {', '.join(missing)}")
    try:
        media_id = upload_picture(os.path.join(ROOT, d["card"]), keys)
    except RuntimeError as err:
        sys.exit(f"Picture upload failed, so nothing was posted: {err}")  # a bare text post says too little
    try:
        tid = post(text, keys, media_id)
    except RuntimeError as err:
        sys.exit(f"X post failed: {err}")
    record(state, STATE_PATH, "posted", {"id": d["id"], "day": today, "at": stamp, "x": tid})
    print(f"Posted: https://x.com/i/web/status/{tid}")


if __name__ == "__main__":
    main()
