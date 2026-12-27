"""Shared pieces of the X and Bluesky posters: picking the day's draft and checking it.

A draft in social/queue.json has "text" ending in one link to a uapdate.com page, and a
"card" picture. split() separates the lead from the link; each network then builds its own post:
X gets the lead with no link at all (a post with a link costs about 13 times more there), and
Bluesky gets the lead with the link as a preview card under it.
"""
import datetime, hashlib, json, os, re, subprocess
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "social")
QUEUE_PATH, CFG_PATH = os.path.join(HERE, "queue.json"), os.path.join(HERE, "config.json")
_SITE_CFG = json.load(open(os.path.join(ROOT, "site.json"), encoding="utf-8"))
SITE = f"https://{_SITE_CFG['domain']}" if _SITE_CFG.get("domain") else _SITE_CFG["github_pages"]
MAX_AGE_DAYS = 2
URL = re.compile(r"https?://\S+")
# Anything X or Bluesky might turn into a link by itself, such as a bare uapdate.com.
BARE_DOMAIN = re.compile(r"\b[\w-]+(\.[\w-]+)*\.(com|org|net|gov|mil|edu|io|co|news|tv|us|uk|ca|au|ly|me|app|social|ai|info)\b", re.I)
# Words that state a claim as settled fact or hype it; a draft containing one is held back.
BANNED = re.compile(r"\b(confirm(s|ed)?|proof|proves?|proven|undeniable|definitive(ly)?|bombshell|breaking|shocking|100%)\b|!", re.I)


def load(path, default):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else default


def save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False); f.write("\n")


def config(network):
    return load(CFG_PATH, {}).get(network, {})


def now_et():
    return datetime.datetime.now(ZoneInfo("America/New_York"))


def split(text):
    """(lead, link): the draft's words, and the one link it ends with (or "")."""
    urls = URL.findall(text)
    link = urls[-1] if urls else ""
    lead = text.replace(link, "").strip() if link else text.strip()
    return lead, link


def next_draft(state):
    """The newest draft from the last two days that this network hasn't posted or skipped."""
    seen = {p["id"] for p in state["posted"] + state["skipped"]}
    since = (now_et().date() - datetime.timedelta(days=MAX_AGE_DAYS)).isoformat()
    drafts = [p for p in load(QUEUE_PATH, {"posts": []})["posts"] if p["id"] not in seen and p["at"] >= since]
    return drafts[-1] if drafts else None


def page_file(link):
    return os.path.join(ROOT, urlparse(link).path.lstrip("/"), "index.html")


def check(post, text, limit, link_required):
    """Reasons this post must not go out; an empty list means it passes.

    text is what the network will show (without the link for X); limit is its character limit."""
    why = []
    if not text.strip():
        return ["empty text"]
    if len(text) > limit:
        why.append(f"too long ({len(text)} of {limit} characters)")
    if URL.search(text) or BARE_DOMAIN.search(text):
        why.append(f"the post text has a link or web address in it ({(URL.search(text) or BARE_DOMAIN.search(text)).group(0)})")
    _, link = split(post.get("text", ""))
    if link_required:
        if not link.startswith(SITE + "/"):
            why.append(f"the draft's link is missing or outside the site: {link or 'none'}")
        elif not os.path.exists(page_file(link)):
            why.append(f"linked page is not on the site: {urlparse(link).path}")
    m = BANNED.search(text)
    if m:
        why.append(f"states a claim too strongly or hypes it ({m.group(0)!r})")
    if post.get("kind") == "receipts":
        rid = post["id"].removeprefix("receipts-")
        rv = load(os.path.join(ROOT, "newsletter", "review.json"), {})
        if rid not in rv.get("ok", []) or rid in rv.get("held", []):
            why.append("the news brief is no longer passed by the morning check")
    card = post.get("card")
    if not card or not os.path.exists(os.path.join(ROOT, card)):
        why.append(f"picture is missing: {card or 'none'}")
    elif os.path.getsize(os.path.join(ROOT, card)) > 950_000:
        why.append("picture is over the 950 KB limit")
    return why


def record(state, path, key, entry, cap=500):
    state[key] = (state[key] + [entry])[-cap:]
    save(path, state)


# ---------- tokens kept encrypted in the repo (X and Instagram renew theirs) ----------

def token_seed(secret):
    """A short fingerprint of the secret a saved token came from, so a replaced secret wins."""
    return hashlib.sha256(secret.encode()).hexdigest()[:16]


def _openssl(args, data, key):
    r = subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-a", "-A", *args, "-pass", "env:TOKEN_KEY"],
                       input=data, capture_output=True, env={**os.environ, "TOKEN_KEY": key})
    if r.returncode:
        raise RuntimeError(f"openssl failed: {r.stderr.decode(errors='replace')[:200]}")
    return r.stdout


def encrypt(data, key):
    return _openssl(["-salt"], data, key)


def decrypt(data, key):
    return _openssl(["-d"], data, key)
