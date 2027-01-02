#!/usr/bin/env python3
"""Instagram: turn the day's social draft into a tall picture post, and post it.

    python3 social/instagram.py make             # make the picture and caption for the newest draft
    python3 social/instagram.py post             # post it (only in "live" mode), once its picture is online
    python3 social/instagram.py samples ID ...   # make pictures for these draft ids into assets/ig/samples/
    python3 social/instagram.py samples --reel ID ...   # the same, plus a Reel (MP4 and cover) for each
    python3 social/instagram.py --preview        # print the caption that would be used, touch nothing
    python3 social/instagram.py whoami           # check the IG_TOKEN secret: which account it would post as

Run from the repo root, after social/generate.py (.github/workflows/social-drafts.yml does this every day).
Only "quote" and "checkin" drafts become Instagram posts; at most "max_per_day" (default 1) a day.

The picture is 1080x1350 (4:5, the tallest Instagram allows): an AI illustration (Gemini, the same
style as the news pictures: flat, violet, clearly not a photo, no saucers, no real faces) under the
headline, with "AI illustration" and "Unverified claim" printed on it. Every post is also sent with
Instagram's own AI label (is_ai_generated), since Instagram stopped recommending unlabeled realistic
AI images in December 2026. Without GEMINI_API_KEY the picture uses a plain starfield instead.

The caption is the draft's own checked words plus where the claim was heard, its sourcing label,
"link in bio" and a few hashtags. Instagram captions can't hold clickable links.

social/config.json, block "instagram":
  "mode": "off" | "dry_run" (make the picture and caption, post nothing) | "live".
  "max_per_day": the most posts per day.
  "hashtags": the caption's last line.
  "format": "picture" (default: the 1080x1350 picture) | "reel" (a 1080x1920 video of the same post, made by
      social/reels.py, with its last frame as the cover). If the Reel can't be made, the picture is posted instead.
      A posted Reel's video is deleted from the repository (only the cover stays), to keep the site small.

Posting needs the repository secret IG_TOKEN, the token from the Meta app dashboard. Any of Meta's three
setups works, and the code tells them apart by trying the token:
  Unified Login (new apps since late 2026: Use cases > Manage messaging & content on Instagram > API setup
      with Unified login > Generate token; the app must belong to a business portfolio, no Facebook Page).
      graph.facebook.com; the account comes from /me/assigned_instagram_accounts.
  Facebook Login (older setup: needs a Facebook Page linked to the Instagram account).
      graph.facebook.com; the account comes from the Page's instagram_business_account.
  Instagram Login (apps made before Meta closed it to new apps). graph.instagram.com; the token lasts
      60 days, so each run renews it once it is a week old and keeps the newest one encrypted in
      social/ig_token.enc. Only this setup needs IG_TOKEN_KEY (any long random string, used only to encrypt
      that file). Replacing the IG_TOKEN secret overrides the file.
IG_USER_ID (optional) names the Instagram account when the token reaches more than one.
Standard library plus Pillow and the openssl command.
"""
import base64, datetime, io, json, os, sys, time, urllib.error, urllib.request
from urllib.parse import urlencode

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from post_common import HERE, ROOT, SITE, check, config, decrypt, encrypt, load, now_et, record, split, token_seed  # noqa: E402
import cards  # noqa: E402

STATE_PATH = os.path.join(HERE, "ig_state.json")
TOKEN_PATH = os.path.join(HERE, "ig_token.enc")
OUT = os.path.join(ROOT, "assets", "ig")
IG_GRAPH, FB_GRAPH = "https://graph.instagram.com/v26.0", "https://graph.facebook.com/v26.0"
W, H = 1080, 1350
LIMIT, KINDS, MAX_AGE_DAYS = 2200, ("quote", "checkin"), 2
from generate import SHOWS  # noqa: E402  (show names live in one place: social/generate.py)
EV = {"claim": "Unsourced claim", "secondhand": "Secondhand account", "firsthand": "Firsthand account",
      "documents": "Documents cited", "official": "Official record", "disputed": "Disputed"}
DEFAULT_TAGS = "#UAP #UFO #UAPdisclosure #UFOnews #disclosure"

# ---------- what the post says ----------


def episodes():
    return {e["s"]: e for e in load(os.path.join(ROOT, "data", "episodes.json"), [])}


def fd(d):
    x = datetime.date.fromisoformat(d)
    return f"{x:%b} {x.day}, {x.year}"


def spec(draft, eps):
    """(kicker, headline, scene, where, label, sub): the picture's words and what the illustration shows."""
    kind, did = draft["kind"], draft["id"]
    if kind == "quote":
        e = eps.get(did.removeprefix("quote-"))
        if not e or not e.get("hk"):
            return None
        hk = e["hk"]
        who = hk.get("who") or e["g"]
        return (f"{who} on {SHOWS.get(e['sh'], e['sh'])}", f"\u201c{hk['q'].strip().rstrip('.')}\u201d",
                hk["set"], f"Heard on {SHOWS.get(e['sh'], e['sh'])}, in an episode posted {fd(e['d'])}.", "Unverified claim",
                f"{hk['set'].strip()} {hk.get('ask', '').strip()}".strip())
    if kind == "checkin":
        slug = next((s for s in eps if did.startswith(f"checkin-{s}-")), None)
        if not slug:
            return None
        e = eps[slug]
        th = did.removeprefix(f"checkin-{slug}-")
        c = next((c for c in e.get("cl", []) if c.get("th") == th), None)
        if not c:
            return None
        return (f"Check-in · said {fd(e['d'])}", "Did it happen yet?", c["x"],
                f"Said on {SHOWS.get(e['sh'], e['sh'])}, in an episode posted {fd(e['d'])}.", EV.get(c.get("ev"), "Unverified claim"),
                c["x"])
    return None


def caption(draft, sp, tags):
    lead, _ = split(draft["text"])
    if draft["kind"] == "checkin" and lead.startswith("Check-in. "):
        lead = lead.removeprefix("Check-in. ")
    where, label = sp[3], sp[4]
    how = "It is the speaker's own account and hasn't been independently verified." if label == "Unverified claim" else f"Sourcing: {label.lower()}, not independently verified."
    return (f"{lead}\n\n{where} {how}\n\n"
            f"The full summary, with sources: link in bio.\n\n{tags}").strip()


# ---------- the picture ----------
SCENE_STYLE = ("Editorial illustration for a news website, tall portrait 4:5. Style: flat, minimal, modern vector illustration "
               "with subtle grain and soft glow; a deep night-violet palette (near-black #121017, violet #b49cff and lavender "
               "accents, a little warm contrast). Clearly an illustration, never photorealistic. No text, letters, numbers, "
               "logos or watermarks. No recognizable real people: any person is an anonymous silhouette. No flying saucers, "
               "triangles or classic UFO shapes; unexplained objects appear only as small glowing points of light. No gore. "
               "Keep the lower third dark and simple, since a headline goes there.")
MODELS = [m for m in os.environ.get("GEMINI_IMAGE_MODELS", "gemini-3.1-flash-lite-image,gemini-nano-banana-2.1,gemini-nano-banana-3,gemini-3.1-flash-image").split(",") if m]


def gemini(text, key, ratio="4:5"):
    """Raw image bytes from the first Gemini image model this key can use (the news pictures' models and order)."""
    last = None
    for model in MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for gc in ({"responseModalities": ["IMAGE"], "responseFormat": {"image": {"aspectRatio": ratio}}},
                   {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": ratio}}):
            req = urllib.request.Request(url, data=json.dumps({"contents": [{"parts": [{"text": text}]}], "generationConfig": gc}).encode(),
                                         headers={"x-goog-api-key": key, "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    data = json.load(r)
            except urllib.error.HTTPError as e:
                last = f"{model}: HTTP {e.code} {e.read().decode('utf-8', 'replace')[:200]}"
                if e.code == 400:
                    continue  # the other option names
                break  # 403/404: this model isn't available to the key
            for c in data.get("candidates", []):
                for p in c.get("content", {}).get("parts", []):
                    inl = p.get("inlineData") or p.get("inline_data")
                    if inl and inl.get("data") and not p.get("thought"):
                        return base64.b64decode(inl["data"])
            last = f"{model}: no image in the answer"
            break
    raise RuntimeError(last or "no image model")


def background(scene, ratio="4:5", W=W, H=H):
    """The illustration, cropped to WxH (1080x1350, or 1080x1920 for a Reel); a starfield when there is no key or the call fails."""
    from PIL import Image, ImageDraw, ImageFilter
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        try:
            style = SCENE_STYLE if ratio == "4:5" else SCENE_STYLE.replace("tall portrait 4:5", f"tall vertical {ratio}").replace(
                "Keep the lower third dark and simple, since a headline goes there.", "Put the subject in the upper half; keep the lower half dark and simple, since words go there.")
            im = Image.open(io.BytesIO(gemini(f"{style}\nScene, loosely inspired by this story: {scene}", key, ratio))).convert("RGB")
            w, h = im.size
            if w / h > W / H:
                nw = round(h * W / H); im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
            else:
                nh = round(w * H / W); im = im.crop((0, 0, w, nh))  # keep the top: the headline covers the bottom
            return im.resize((W, H), Image.LANCZOS), True
        except Exception as err:  # noqa: BLE001  a missing picture must not stop the post
            print(f"No AI illustration ({err}); using the plain background.", file=sys.stderr)
    import random
    rnd = random.Random(scene)
    im = Image.new("RGB", (W, H), cards.BG)
    glow = Image.new("RGB", (W // 4, H // 4), cards.BG)
    ImageDraw.Draw(glow).ellipse([60, 40, 210, 190], fill=(58, 44, 96))
    im = Image.blend(im, glow.filter(ImageFilter.GaussianBlur(30)).resize((W, H)), 0.9)
    d = ImageDraw.Draw(im)
    for _ in range(220):
        x, y, r = rnd.randrange(W), rnd.randrange(int(H * .7)), rnd.choice((1, 1, 1, 2))
        v = rnd.randrange(120, 235)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(v, v - 8, min(255, v + 20)))
    return im, False


def logo(d, x, y, size):
    """The three-dot triangle and the UAPdate wordmark, right-aligned at (x, y)."""
    f = cards._font("Newsreader-Bold.ttf", size)
    tw = d.textlength("UAPdate", font=f)
    d.text((x, y), "UAPdate", font=f, fill=cards.INK, anchor="rm")
    r, s = size * .13, size * .3
    cx, cy = x - tw - s - 14, y
    for dx, dy in ((0, -s * .55), (-s * .62, s * .5), (s * .62, s * .5)):
        d.ellipse([cx + dx - r, cy + dy - r, cx + dx + r, cy + dy + r], fill=cards.VIOLET)


def draw(path, sp):
    from PIL import Image, ImageDraw
    kicker, headline, scene, _, label, sub = sp
    im, ai = background(scene)
    # darken the lower part so the words read on any picture
    shade = Image.new("L", (1, H))
    top = int(H * .42)
    for y in range(H):
        shade.putpixel((0, y), 0 if y < top else min(235, int(235 * ((y - top) / (H * .3)) ** 1.2)))
    im = Image.composite(Image.new("RGB", (W, H), cards.BG), im, shade.resize((W, H)))
    d = ImageDraw.Draw(im)
    pad = 64
    # headline: as large as fits in four lines
    for size in (92, 84, 76, 68, 60, 54):
        f = cards._font("Inter-Bold.otf", size)
        lines = cards._wrap(d, headline, f, W - 2 * pad)
        if len(lines) <= 4:
            break
    lh = int(size * 1.12)
    subf = cards._font("Inter-Medium.otf", 32)
    sub_lines = cards._wrap(d, sub, subf, W - 2 * pad)
    if len(sub_lines) > 4:
        sub_lines = sub_lines[:4]; sub_lines[-1] = sub_lines[-1].rstrip(",;:.") + " …"
    y = H - 140 - len(lines) * lh - (len(sub_lines) * 44 + 22 if sub_lines else 0)
    kf = cards._font("Inter-Bold.otf", 30)
    d.rectangle([pad, y - 70, pad + 8, y - 34], fill=cards.VIOLET)
    d.text((pad + 24, y - 52), kicker.upper(), font=kf, fill=cards.VIOLET, anchor="lm")
    for line in sub_lines:  # the setup, small, then the quote as the punchline
        d.text((pad, y), line, font=subf, fill=(206, 200, 220)); y += 44
    if sub_lines:
        y += 22
    for line in lines:
        d.text((pad, y), line, font=f, fill=cards.INK); y += lh
    d.rectangle([0, H - 96, W, H - 92], fill=cards.VIOLET)
    sf = cards._font("Inter-Medium.otf", 24)
    note = f"{label} · AI illustration" if ai else label
    d.text((pad, H - 46), note, font=sf, fill=cards.MUTE, anchor="lm")
    logo(d, W - pad, H - 46, 40)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path, "JPEG", quality=88, progressive=True)
    return ai


# ---------- the Instagram API ----------


def _api(method, path, params, token, graph=IG_GRAPH):
    url = f"{graph}/{path}"
    data = None
    if method == "GET":
        url += "?" + urlencode(params)
    else:
        data = urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as err:
        raise RuntimeError(f"{path}: {err.code} {err.read().decode(errors='replace')[:400]}") from None


def access_token(secret, key):
    """The newest token: the saved one if it came from this secret, renewed once it is a week old."""
    tok, made = secret, None
    if os.path.exists(TOKEN_PATH):
        try:
            saved = json.loads(decrypt(open(TOKEN_PATH, "rb").read(), key))
            if saved.get("seed") == token_seed(secret):
                tok, made = saved["token"], saved.get("at")
        except (RuntimeError, ValueError, KeyError):
            print("Couldn't read the saved Instagram token; using the IG_TOKEN secret.")
    age = (time.time() - made) if made else None
    if age is None or age > 7 * 86400:
        try:  # works only once a token is a day old; until then the current one is fine
            r = urllib.request.urlopen("https://graph.instagram.com/refresh_access_token?" +
                                       urlencode({"grant_type": "ig_refresh_token", "access_token": tok}), timeout=60)
            tok = json.loads(r.read())["access_token"]
            made = time.time()
        except urllib.error.HTTPError as err:
            print(f"Token not renewed this time ({err.code}); using the current one.")
            made = made or time.time() - 6 * 86400  # try again tomorrow
        with open(TOKEN_PATH, "wb") as f:
            f.write(encrypt(json.dumps({"seed": token_seed(secret), "token": tok, "at": made}).encode(), key) + b"\n")
    return tok


def account(token, key, want=""):
    """(graph host, token, Instagram account id) for whichever of Meta's setups made the token."""
    try:  # Instagram Login token
        uid = _api("GET", "me", {"fields": "user_id"}, token)["user_id"]
        if not key:
            print("IG_TOKEN_KEY is missing, so the token can't be renewed; it stops working after 60 days.")
            return IG_GRAPH, token, want or uid
        return IG_GRAPH, access_token(token, key), want or uid
    except RuntimeError:
        pass
    ids = []
    try:  # Unified Login: accounts shared with the app
        ids = [a["id"] for a in _api("GET", "me/assigned_instagram_accounts", {"fields": "id,username"}, token, FB_GRAPH).get("data", [])]
    except RuntimeError as err:
        print(f"Not a Unified Login token ({str(err)[:120]}).")
    if not ids:  # Facebook Login: the Instagram account linked to each Page
        pages = _api("GET", "me/accounts", {"fields": "instagram_business_account"}, token, FB_GRAPH).get("data", [])
        ids = [p["instagram_business_account"]["id"] for p in pages if p.get("instagram_business_account")]
    if want:
        return FB_GRAPH, token, want
    if len(ids) != 1:
        raise RuntimeError(f"the token reaches {len(ids)} Instagram accounts; set IG_USER_ID to the one to post to")
    return FB_GRAPH, token, ids[0]


def publish(image_url, text, alt, token, user_id, graph=IG_GRAPH):
    c = _api("POST", f"{user_id}/media", {"image_url": image_url, "caption": text, "alt_text": alt[:1000],
                                          "is_ai_generated": "true"}, token, graph)["id"]
    for _ in range(30):  # Meta suggests checking about once a minute for up to five
        st = _api("GET", c, {"fields": "status_code"}, token, graph).get("status_code")
        if st == "FINISHED":
            break
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram couldn't use the picture ({st})")
        time.sleep(10)
    return _api("POST", f"{user_id}/media_publish", {"creation_id": c}, token, graph)["id"]


def wait_online(url, minutes=8, kind="image/jpeg"):
    """GitHub Pages takes a minute or two to publish a new picture; Instagram needs it public."""
    for _ in range(minutes * 4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20) as r:
                if r.status == 200 and r.headers.get("Content-Type", "").startswith(kind):
                    return True
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(15)
    return False


# ---------- the steps ----------


def todays_draft(state):
    seen = {p["id"] for p in state["posted"] + state["skipped"]} | {p["id"] for p in state.get("ready", [])}
    since = (now_et().date() - datetime.timedelta(days=MAX_AGE_DAYS)).isoformat()
    drafts = [p for p in load(os.path.join(HERE, "queue.json"), {"posts": []})["posts"]
              if p["id"] not in seen and p["at"] >= since and p.get("kind") in KINDS]
    return drafts[-1] if drafts else None


def build(d, eps, cfg, folder=OUT):
    sp = spec(d, eps)
    if not sp:
        return None, ["no episode data for this draft"]
    text = caption(d, sp, cfg.get("hashtags", DEFAULT_TAGS))
    pic = os.path.join(folder, f"{d['id']}.jpg")
    why = check({**d, "card": os.path.relpath(pic, ROOT) if os.path.exists(pic) else d.get("card")}, text, LIMIT, link_required=False)
    return (sp, text, pic), why


def make(cfg, state, preview=False):
    d = todays_draft(state)
    if not d:
        print("No new quote or check-in draft for Instagram."); return
    today, stamp = now_et().date().isoformat(), now_et().isoformat(timespec="seconds")
    built, why = build(d, episodes(), cfg)
    if built:
        print(f"--- {d['id']}\n{built[1]}")
    if why:
        print("Held back: " + "; ".join(why))
        if not preview:
            record(state, STATE_PATH, "skipped", {"id": d["id"], "day": today, "at": stamp, "why": why})
        return
    if preview:
        return
    sp, text, pic = built
    ai = draw(pic, sp)
    entry = {"id": d["id"], "day": today, "at": stamp, "picture": os.path.relpath(pic, ROOT), "caption": text, "ai": ai,
             "alt": f"{'AI illustration' if ai else 'Picture'} with the headline {sp[1]} ({sp[0]})."}
    if cfg.get("format") == "reel":
        try:
            entry.update(reel(d["id"], sp, OUT))
        except Exception as err:  # noqa: BLE001  the picture post still goes out
            print(f"No Reel ({err}); posting the picture instead.", file=sys.stderr)
    record(state, STATE_PATH, "ready", entry, cap=20)
    print(f"Picture made: {entry['picture']}")


def reel(did, sp, folder):
    """Make the Reel for a draft: {"video", "cover", "ai"} paths relative to the repo."""
    import reels
    bg, ai = background(sp[2], "9:16", reels.W, reels.H)
    vid = os.path.join(folder, f"{did}.mp4")
    cover, _ = reels.render(vid, sp, bg, did)
    return {"video": os.path.relpath(vid, ROOT), "cover": os.path.relpath(cover, ROOT), "ai": ai}


def publish_reel(video_url, cover_url, text, token, user_id, graph=IG_GRAPH):
    """Reels take a public MP4 URL; Instagram fetches and processes it, which can take a few minutes."""
    c = _api("POST", f"{user_id}/media", {"media_type": "REELS", "video_url": video_url, "cover_url": cover_url, "caption": text,
                                          "share_to_feed": "true", "is_ai_generated": "true"}, token, graph)["id"]
    for _ in range(40):
        st = _api("GET", c, {"fields": "status_code"}, token, graph).get("status_code")
        if st == "FINISHED":
            break
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram couldn't use the video ({st})")
        time.sleep(15)
    else:
        raise RuntimeError("Instagram was still processing the video after 10 minutes")
    return _api("POST", f"{user_id}/media_publish", {"creation_id": c}, token, graph)["id"]


def post(cfg, state):
    since = (now_et().date() - datetime.timedelta(days=MAX_AGE_DAYS)).isoformat()
    ready = [r for r in state.get("ready", []) if r["day"] >= since]  # older pictures are no longer news
    if not ready:
        print("Nothing ready for Instagram."); return
    today, stamp = now_et().date().isoformat(), now_et().isoformat(timespec="seconds")
    if sum(1 for p in state["posted"] if p["day"] == today) >= cfg.get("max_per_day", 1):
        print("Already posted today."); return
    p = ready[-1]
    if cfg.get("mode") != "live":
        state["ready"] = [r for r in ready if r["id"] != p["id"]]
        record(state, STATE_PATH, "skipped", {"id": p["id"], "day": today, "at": stamp, "why": ["dry run: picture made, not posted"]})
        print("Dry run: nothing was posted."); return
    secret, key = os.environ.get("IG_TOKEN", "").strip(), os.environ.get("IG_TOKEN_KEY", "").strip()
    if not secret:
        sys.exit("Missing repository secret: IG_TOKEN")
    is_reel = bool(p.get("video")) and os.path.exists(os.path.join(ROOT, p["video"]))
    url = f"{SITE}/{p['video'] if is_reel else p['picture']}"
    if not wait_online(url, kind="video/mp4" if is_reel else "image/jpeg") or (is_reel and not wait_online(f"{SITE}/{p['cover']}")):
        sys.exit(f"The {'video' if is_reel else 'picture'} isn't online yet ({url}); it will be tried on the next run.")
    try:
        graph, token, uid = account(secret, key, os.environ.get("IG_USER_ID", "").strip())
        if is_reel:
            mid = publish_reel(url, f"{SITE}/{p['cover']}", p["caption"], token, uid, graph)
        else:
            mid = publish(url, p["caption"], p["alt"], token, uid, graph)
        link = _api("GET", mid, {"fields": "permalink"}, token, graph).get("permalink", "")
    except RuntimeError as err:
        record(state, STATE_PATH, "errors", {"id": p["id"], "at": stamp, "error": str(err)[:300]}, cap=50)
        sys.exit(f"Instagram post failed: {err}")
    state["ready"] = [r for r in ready if r["id"] != p["id"]]
    if is_reel:  # Instagram has its own copy now; the video would only make the site bigger
        os.remove(os.path.join(ROOT, p["video"]))
    record(state, STATE_PATH, "posted", {"id": p["id"], "day": today, "at": stamp, "media": mid, "link": link,
                                         **({"format": "reel"} if is_reel else {})})
    print(f"Posted: {link or mid}")


def samples(ids, cfg, reels_too=False):
    queue = {p["id"]: p for p in load(os.path.join(HERE, "queue.json"), {"posts": []})["posts"]}
    eps = episodes()
    folder = os.path.join(OUT, "samples")
    for i in ids:
        d = queue.get(i) or ({"id": i, "kind": "quote", "at": "", "text": ""} if i.startswith("quote-") else None)
        if d and not d["text"] and d["kind"] == "quote":  # an episode hook that hasn't been drafted yet
            import generate
            hk = eps.get(i.removeprefix("quote-"), {}).get("hk")
            d["text"] = generate.quote_text(hk) if hk else ""
        built, why = build(d, eps, cfg, folder) if d else (None, ["not in the queue"])
        if not built:
            print(f"{i}: {'; '.join(why)}"); continue
        draw(built[2], built[0])
        if reels_too:
            try:
                r = reel(i, built[0], folder)
                print(f"{i}: {r['video']}")
            except Exception as err:  # noqa: BLE001
                print(f"{i}: no Reel ({err})")
        with open(built[2][:-4] + ".txt", "w", encoding="utf-8") as f:
            f.write(built[1] + "\n")
        print(f"{i}: {os.path.relpath(built[2], ROOT)}" + (f" (check: {'; '.join(why)})" if why else ""))


def whoami():
    """Check the IG_TOKEN secret without posting: which setup made it and which account it reaches."""
    secret = os.environ.get("IG_TOKEN", "").strip()
    if not secret:
        sys.exit("Missing repository secret: IG_TOKEN")
    try:
        graph, token, uid = account(secret, os.environ.get("IG_TOKEN_KEY", "").strip(), os.environ.get("IG_USER_ID", "").strip())
        me = _api("GET", uid, {"fields": "username"}, token, graph)
    except RuntimeError as err:
        sys.exit(f"The token didn't work: {err}")
    setup = "Instagram Login" if graph == IG_GRAPH else "Unified or Facebook Login"
    print(f"OK: {setup}, posting as @{me.get('username', '?')} (account {uid}).")


def main():
    args = sys.argv[1:]
    if args and args[0] == "whoami":
        return whoami()
    cfg = config("instagram")
    state = load(STATE_PATH, {"posted": [], "skipped": [], "ready": [], "errors": []})
    for k in ("posted", "skipped", "ready", "errors"):
        state.setdefault(k, [])
    if args and args[0] == "samples":
        return samples([a for a in args[1:] if a != "--reel"], cfg, "--reel" in args)
    if "--preview" in args:
        return make(cfg, state, preview=True)
    if cfg.get("mode", "off") == "off":
        print("Instagram is off (social/config.json)."); return
    if args and args[0] == "post":
        return post(cfg, state)
    return make(cfg, state)


if __name__ == "__main__":
    main()
