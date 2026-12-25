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

Live mode signs in with OAuth 2.0 (X apps made on or after Dec 1, 2026 can't use OAuth 1.0a)
and needs three repository secrets, all printed by the one-time sign-in script social/x_auth.py:
X_CLIENT_ID, X_REFRESH_TOKEN and X_TOKEN_KEY. The renewed sign-in is kept encrypted in
social/x_token.enc. Standard library plus the openssl command.
"""
import hashlib, json, os, sys, urllib.error, urllib.request, uuid
from urllib.parse import urlencode

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from post_common import HERE, ROOT, check, config, load, next_draft, now_et, record, split  # noqa: E402

STATE_PATH = os.path.join(HERE, "x_state.json")
TWEETS, MEDIA = "https://api.x.com/2/tweets", "https://api.x.com/2/media/upload"
TOKEN = "https://api.x.com/2/oauth2/token"
TOKEN_PATH = os.path.join(HERE, "x_token.enc")
LIMIT = 280


TAILS = {"quote": "",  # complete on its own: the quote is the punchline
         "receipts": "What the documents say is in the picture. Sources: link in our bio.",
         "checkin": "Details in the picture. Link in our bio."}
TAIL = "Who said what is in the picture. Full timeline and sources: link in our bio."


def x_text(draft_text, kind=""):
    """The draft without its link. A closing sentence that pointed at the link ("...sourced:")
    is dropped, and the post points at the picture and the profile instead."""
    lead, _ = split(draft_text)
    if lead.endswith(":"):
        cut = max(lead.rfind(". "), lead.rfind("\n"))
        lead = lead[:cut + 1].rstrip() if cut > 0 else lead[:-1].rstrip() + "."
    tail = TAILS.get(kind, TAIL)
    tail = "\n\n" + tail if tail else ""
    room = LIMIT - len(tail)
    if len(lead) > room:
        lead = lead[:room - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return lead + tail


# ---------- X API (OAuth 2.0 user context) ----------
# X apps made on or after Dec 1, 2026 can't use OAuth 1.0a. The one-time sign-in (social/x_auth.py,
# run on James's computer) gives a refresh token. Every use of a refresh token returns a new one
# and ends the old, so the newest is kept encrypted in social/x_token.enc (openssl AES-256, key in
# the X_TOKEN_KEY secret) and committed by the workflow. When the X_REFRESH_TOKEN secret is
# replaced (a fresh sign-in), the file is ignored and the secret is used again.

def _seed(tok):
    return hashlib.sha256(tok.encode()).hexdigest()[:16]


def _openssl(args, data, key):
    import subprocess
    r = subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-a", "-A", *args, "-pass", "env:X_TOKEN_KEY"],
                       input=data, capture_output=True, env={**os.environ, "X_TOKEN_KEY": key})
    if r.returncode:
        raise RuntimeError(f"openssl failed: {r.stderr.decode(errors='replace')[:200]}")
    return r.stdout


def current_refresh_token(secret_tok, key):
    if os.path.exists(TOKEN_PATH):
        try:
            saved = json.loads(_openssl(["-d"], open(TOKEN_PATH, "rb").read(), key))
            if saved.get("seed") == _seed(secret_tok):
                return saved["token"]
        except (RuntimeError, ValueError, KeyError):
            print("Couldn't read the saved X sign-in; using the X_REFRESH_TOKEN secret.")
    return secret_tok


def save_refresh_token(tok, secret_tok, key):
    with open(TOKEN_PATH, "wb") as f:
        f.write(_openssl(["-salt"], json.dumps({"seed": _seed(secret_tok), "token": tok}).encode(), key) + b"\n")


def access_token(client_id, secret_tok, key):
    """Trade the newest refresh token for a two-hour access token, and keep the new refresh token."""
    body = urlencode({"grant_type": "refresh_token", "refresh_token": current_refresh_token(secret_tok, key),
                      "client_id": client_id}).encode()
    req = urllib.request.Request(TOKEN, data=body, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            tok = json.loads(r.read())
    except urllib.error.HTTPError as err:
        raise RuntimeError(f"sign-in refresh: {err.code} {err.read().decode(errors='replace')[:300]} "
                           "(if this repeats, run social/x_auth.py again and replace X_REFRESH_TOKEN)") from None
    if tok.get("refresh_token"):
        save_refresh_token(tok["refresh_token"], secret_tok, key)  # saved before posting, so it is never lost
    return tok["access_token"]


def _send(url, body, ctype, token):
    req = urllib.request.Request(url, method="POST", data=body)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as err:
        raise RuntimeError(f"{err.code} {err.read().decode(errors='replace')[:500]}") from None


def upload_picture(path, token):
    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"media_category\"\r\n\r\ntweet_image\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"media\"; filename=\"card.png\"\r\nContent-Type: image/png\r\n\r\n").encode()
    body += open(path, "rb").read() + f"\r\n--{b}--\r\n".encode()
    return _send(MEDIA, body, f"multipart/form-data; boundary={b}", token)["data"]["id"]


def post(text, token, media_id=None):
    payload = {"text": text}
    if media_id:
        payload["media"] = {"media_ids": [media_id]}
    return _send(TWEETS, json.dumps(payload).encode(), "application/json", token)["data"]["id"]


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

    env = {k: os.environ.get(k, "").strip() for k in ("X_CLIENT_ID", "X_REFRESH_TOKEN", "X_TOKEN_KEY")}
    missing = [k for k, v in env.items() if not v]
    if missing:
        sys.exit(f"Missing repository secrets: {', '.join(missing)}")
    try:
        token = access_token(env["X_CLIENT_ID"], env["X_REFRESH_TOKEN"], env["X_TOKEN_KEY"])
    except RuntimeError as err:
        sys.exit(f"X sign-in failed: {err}")
    try:
        media_id = upload_picture(os.path.join(ROOT, d["card"]), token)
    except RuntimeError as err:
        sys.exit(f"Picture upload failed, so nothing was posted: {err}")  # a bare text post says too little
    try:
        tid = post(text, token, media_id)
    except RuntimeError as err:
        sys.exit(f"X post failed: {err}")
    record(state, STATE_PATH, "posted", {"id": d["id"], "day": today, "at": stamp, "x": tid})
    print(f"Posted: https://x.com/i/web/status/{tid}")


if __name__ == "__main__":
    main()
