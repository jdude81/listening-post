#!/usr/bin/env python3
"""Write UAPdate's social posts from the site's own data, one a day at most.

    python3 social/generate.py            # add today's post (if any) to social/queue.json
    python3 social/generate.py --preview  # print every candidate, touch nothing

Run from the repo root. Nothing here posts anything: it only drafts. The posting scripts (x_post.py, bsky_post.py) read
social/queue.json, and social/config.json's "mode" decides whether they post or only draft.

Formats, best first (see the "UAPdate hands-off growth plan" doc). social/config.json's
"formats" list says which run (default: checkin and quote; James chose the quote style on Dec 25, 2026):
  checkin   A podcast claim carries a follow-up date ("fu": "YYYY-MM-DD" on a claim in
            data/episodes.json, for promises like "answers due within weeks"). On that date,
            post what was said and what the news data shows since.
  quote     An episode's "hk" (hook): the most specific detail someone gave, a short exact quote
            as the punchline, and the catch (unverified, unseen, denied). Newest episode first,
            each episode once. Days with no new hook post nothing.
  cross     A running story picks up a mention on a show that hadn't covered it before:
            post who has said what, with the story page's link.
  receipts  A news brief about government records (kind "records") that the morning check
            passed: post what the document says.
Each draft gets a picture (assets/cards/post-<id>.png) listing the details, so the post text
can stay short. Claims stay in the words of our checked summaries and keep their sourcing label.
"""
import datetime, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from social import cards  # noqa: E402

HERE = os.path.join(ROOT, "social")
QUEUE = os.path.join(HERE, "queue.json")
SITE_CFG = json.load(open(os.path.join(ROOT, "site.json"), encoding="utf-8"))
SITE = f"https://{SITE_CFG['domain']}" if SITE_CFG.get("domain") else SITE_CFG["github_pages"]
SHOWS = {"area52": "Area52", "aa": "American Alchemy", "ted": "Third Eye Drops", "weap": "Weaponized", "rc": "Reality Check", "tup": "That UFO Podcast", "sits": "Somewhere in the Skies"}
EV = {"claim": "Unsourced claim", "secondhand": "Secondhand account", "firsthand": "Firsthand account",
      "documents": "Documents cited", "official": "Official record", "disputed": "Disputed"}
FRESH_DAYS = 7  # a story or brief older than this is no longer news enough to post
HOOK_DAYS = 45  # an episode older than this is too old for a quote post
URL_LEN, LIMIT = 23, 280
BSKY_LIMIT, BSKY_TAGS = 300, 12  # Bluesky's limit, and room for "\n\n#UAP #UFO"
FORMATS = ("checkin", "quote")


def quote_text(hk):
    """The post's words: the setup, the quote as the punchline, then the catch."""
    ask = (hk.get("ask", "").strip() + " ") if hk.get("ask") else ""
    return f"{hk['set'].strip()}\n\n{ask}\u201c{hk['q'].strip()}\u201d\n\n{hk['catch'].strip()}"


def hook_problems(hk):
    """Why a hook can't be posted as written (it is skipped, never cut short)."""
    why = [f"missing {k}" for k in ("set", "q", "catch") if not str(hk.get(k, "")).strip()]
    if why:
        return why
    if len(hk["q"].split()) > 15:
        why.append("quote is over 15 words")
    t = quote_text(hk)
    if len(t) > LIMIT:
        why.append(f"too long for X ({len(t)} of {LIMIT})")
    if len(t) + BSKY_TAGS > BSKY_LIMIT:
        why.append("too long for Bluesky")
    return why


def load(path, default):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else default


def fd(d, year=False):
    x = datetime.date.fromisoformat(d)
    return f"{x:%b} {x.day}" + (f", {x.year}" if year else "")


def story_name(n):
    return "t" + n[1:] if n.startswith("The ") else n


def fit(lead, url):
    """Lead text plus link, within X's 280 characters (a link counts as 23)."""
    room = LIMIT - URL_LEN - 2
    if len(lead) > room:
        lead = lead[:room - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return f"{lead}\n\n{url}"


def candidates(eps, threads, news, review, today):
    since = (today - datetime.timedelta(days=FRESH_DAYS)).isoformat()
    mentions = {}
    for e in eps:
        for c in e.get("cl", []):
            mentions.setdefault(c["th"], []).append((e, c))
    for k in mentions:
        mentions[k].sort(key=lambda p: p[0]["d"])
    story_ok = {k for k, m in mentions.items() if len(m) + sum(k in n.get("th", []) for n in news) >= 2}

    # check-ins: a claim whose follow-up date has come
    for k, m in mentions.items():
        for e, c in m:
            fu = c.get("fu")
            if not fu or not (since <= fu <= today.isoformat()):
                continue
            later = [n for n in news if k in n.get("th", []) and n["d"] > e["d"]]
            who = c.get("who") or e["g"]
            since_line = (f"Since then: {later[0]['h']}" if later else "We haven't seen a public update on it since.")
            url = f"{SITE}/stories/{k}/" if k in story_ok else f"{SITE}/episodes/{e['s']}/"
            lead = f"Check-in. On {fd(e['d'])}, on {SHOWS[e['sh']]}: {c['x']}\n\n{since_line}"
            rows = [(fd(e["d"]), f"{SHOWS[e['sh']]} · {who}", EV.get(c["ev"], ""), c["x"])] + [(fd(n["d"]), f"In the news: {n['h']}", "", "") for n in later[:2]]
            yield (0, ""), f"checkin-{e['s']}-{k}", "checkin", fit(lead, url), ("Check-in", threads[k]["n"], rows)

    # quote: an episode's hook, newest episode first
    hook_since = (today - datetime.timedelta(days=HOOK_DAYS)).isoformat()
    for e in sorted(eps, key=lambda x: x["d"], reverse=True):
        hk = e.get("hk")
        if not hk or e["d"] < hook_since or hook_problems(hk):
            continue
        who = hk.get("who") or e["g"]
        rows = [(fd(e["d"]), f"{SHOWS[e['sh']]} · {who}", "", f"{hk['set'].strip()} {hk['catch'].strip()}")]
        yield ((1, 99999999 - int(e["d"].replace("-", ""))), f"quote-{e['s']}", "quote",
               f"{quote_text(hk)}\n\n{SITE}/episodes/{e['s']}/", ("In their words", f"\u201c{hk['q'].strip()}\u201d", rows))

    # cross: the newest mention of a story comes from a show that hadn't covered it before
    for k, m in mentions.items():
        if k not in story_ok or len(m) < 2:
            continue
        e, c = m[-1]
        if e["d"] < since or e["sh"] in {x["sh"] for x, _ in m[:-1]}:
            continue
        shows = list(dict.fromkeys(SHOWS[x["sh"]] for x, _ in m))
        who = c.get("who") or e["g"]
        n_sh = {2: "Two", 3: "Three", 4: "Four", 5: "Five"}.get(len(shows), str(len(shows)))
        lead = (f"{n_sh} UFO podcasts have now picked up the same story: {story_name(threads[k]['n'])}. "
                f"Latest: {who} on {SHOWS[e['sh']]} ({fd(e['d'])}). Who said what, and how each claim is sourced:")
        rows = [(fd(x["d"]), f"{SHOWS[x['sh']]} · {oc.get('who') or x['g']}", EV.get(oc["ev"], ""), oc["x"]) for x, oc in reversed(m)]
        yield (2, f"{9 - len(shows)}{9999 - int(e['d'].replace('-', '')[4:])}"), f"cross-{k}-{e['s']}", "cross", fit(lead, f"{SITE}/stories/{k}/"), ("Same story, different shows", threads[k]["n"], rows)

    # receipts: a checked records brief
    ok = set(review.get("ok", []))
    for n in news:
        if n["k"] != "records" or n["id"] not in ok or n["d"] < since:
            continue
        src = ", ".join(dict.fromkeys(s["n"] for s in n["src"]))
        lead = f"From the records: {n['h']}. What the documents say, and what they don't:"
        rows = [(fd(n["d"]), f"Source: {src}", "", n["x"])]
        yield (3, ""), f"receipts-{n['id']}", "receipts", fit(lead, f"{SITE}/news/{n['id']}/"), ("The receipts", n["h"], rows)


def clip(d, text, font, width, n):
    """Wrap text into at most n lines, ending with an ellipsis when it was cut."""
    lines = cards._wrap(d, text, font, width)
    if len(lines) <= n:
        return lines
    lines = lines[:n]
    while d.textlength(lines[-1] + " …", font=font) > width:
        lines[-1] = lines[-1].rsplit(" ", 1)[0]
    lines[-1] = lines[-1].rstrip(",;:") + " …"
    return lines


def draw_post_card(path, kicker, title, rows):
    """A share card with the post's details listed: date, who, sourcing label."""
    from PIL import Image, ImageDraw
    W, H, pad = cards.W, cards.H, 72
    im = Image.new("RGB", (W, H), cards.BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 10], fill=cards.VIOLET)
    d.text((pad, 46), "UAPdate", font=cards._font("Newsreader-Bold.ttf", 40), fill=cards.INK)
    d.text((W - pad, 60), kicker.upper(), font=cards._font("Inter-Bold.otf", 22), fill=cards.VIOLET, anchor="ra")
    tl = 3 if len(rows) == 1 else 2
    f = next((cards._font("Newsreader-Bold.ttf", z) for z in (58, 50, 44) if len(cards._wrap(d, title, cards._font("Newsreader-Bold.ttf", z), W - 2 * pad)) <= tl),
             cards._font("Newsreader-Bold.ttf", 44))
    lines = clip(d, title, f, W - 2 * pad, tl)
    y = 120
    for line in lines:
        d.text((pad, y), line, font=f, fill=cards.INK); y += int(f.size * 1.12)
    y += 18
    rf, lf, df = cards._font("Inter-Medium.otf", 25), cards._font("Inter-Bold.otf", 19), cards._font("Inter-Bold.otf", 23)
    xf = cards._font("Inter-Medium.otf", 21)
    detail = len(rows) <= 3  # room for a line of what each person said
    for date, text, label, said in rows[:5 if y < 260 else 4]:
        d.line([pad, y, W - pad, y], fill=cards.RULE, width=2); y += 18
        d.text((pad, y), date, font=df, fill=cards.VIOLET)
        lw = d.textlength(label, font=lf) + 28 if label else 0
        room = W - 2 * pad - 130 - lw - 16
        t = text
        while d.textlength(t, font=rf) > room:
            t = t[:-2].rstrip() + "…" if not t.endswith("…") else t[:-3].rstrip() + "…"
        d.text((pad + 130, y), t, font=rf, fill=cards.INK)
        if label:
            x0 = W - pad - lw
            d.rounded_rectangle([x0, y - 4, W - pad, y + 30], radius=17, outline=cards.VIOLET, width=2)
            d.text((x0 + 14, y + 13), label, font=lf, fill=cards.VIOLET, anchor="lm")
        y += 44
        if detail and said:
            for line in clip(d, said, xf, W - 2 * pad - 130, {1: 5, 2: 3, 3: 1}.get(len(rows), 1)):
                d.text((pad + 130, y), line, font=xf, fill=cards.MUTE); y += 28
            y += 8
        else:
            y += 6
    d.text((pad, H - 44), "Claims are the speakers' own and unverified unless an official record confirms them.",
           font=cards._font("Inter-Medium.otf", 19), fill=cards.MUTE, anchor="lm")
    d.text((W - pad, H - 44), "uapdate.com", font=cards._font("Inter-Bold.otf", 24), fill=cards.INK, anchor="rm")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path)


def main():
    preview = "--preview" in sys.argv[1:]
    today = datetime.date.fromisoformat(os.environ["TODAY"]) if os.environ.get("TODAY") else datetime.date.today()
    eps = load(os.path.join(ROOT, "data", "episodes.json"), [])
    threads = load(os.path.join(ROOT, "data", "threads.json"), {})
    news = sorted(load(os.path.join(ROOT, "data", "news.json"), []), key=lambda n: n["d"], reverse=True)
    review = load(os.path.join(ROOT, "newsletter", "review.json"), {})
    queue = load(QUEUE, {"posts": []})
    formats = set(load(os.path.join(HERE, "config.json"), {}).get("formats", FORMATS))
    for e in eps:
        if e.get("hk") and hook_problems(e["hk"]):
            print(f"Hook for {e['s']} can't be used: {'; '.join(hook_problems(e['hk']))}")
    done = {p["id"] for p in queue["posts"]}
    cands = sorted((c for c in candidates(eps, threads, news, review, today) if c[1] not in done and c[2] in formats), key=lambda c: c[0])
    if preview:
        for _, pid, kind, text, card in cands:
            print(f"--- {pid} ({kind})\n{text}\n[card: {card[0]} | {card[1]} | {len(card[2])} rows]\n")
        print(f"{len(cands)} candidate(s)."); return
    if any(p["at"] == today.isoformat() for p in queue["posts"]):
        print("Already drafted today's post."); return
    if not cands:
        print("Nothing worth posting today."); return
    _, pid, kind, text, (kicker, title, rows) = cands[0]
    card = f"assets/cards/post-{pid}.png"
    try:
        draw_post_card(os.path.join(ROOT, card), kicker, title, rows)
    except ImportError:
        card = ""
        print("Pillow is not installed, so this post has no picture.")
    queue["posts"] = (queue["posts"] + [{"id": pid, "kind": kind, "at": today.isoformat(), "text": text, "card": card}])[-200:]
    with open(QUEUE, "w", encoding="utf-8") as f:
        json.dump(queue, f, indent=1, ensure_ascii=False); f.write("\n")
    print(f"Drafted {pid}:\n{text}")


if __name__ == "__main__":
    main()
