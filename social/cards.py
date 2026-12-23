#!/usr/bin/env python3
"""Share cards: the 1200x630 picture that shows when a UAPdate link is posted on X, Bluesky,
Facebook, Threads, Reddit, iMessage or Slack.

    python3 social/cards.py      # make any missing cards

build.py calls make_cards() on every build. A card is drawn once per news brief or explainer
(assets/cards/news-<id>.png, assets/cards/ex-<key>.png), each story page (story-<thread>.png) plus one for the whole site
(assets/cards/site.png), and redrawn only when its text changes (the text's hash sits in
assets/cards/index.json). Needs Pillow; without it, the build skips cards and pages fall back
to whatever cards already exist.
Fonts are in social/fonts (Newsreader and Inter, both under the SIL Open Font License).
"""
import hashlib, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, "social", "fonts")
OUT = os.path.join(ROOT, "assets", "cards")
W, H = 1200, 630
BG, INK, MUTE, VIOLET, RULE = (18, 16, 23), (236, 232, 244), (166, 159, 179), (180, 156, 255), (50, 45, 60)
STYLE = "v2"  # bump to redraw every card after a design change


def _font(name, size):
    from PIL import ImageFont
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def _wrap(draw, text, font, width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= width or not line:
            line = trial
        else:
            lines.append(line); line = word
    return lines + ([line] if line else [])


def _fit(draw, text, width, max_lines):
    """The largest headline size whose wrapped text fits in max_lines."""
    for size in (78, 70, 64, 58, 52, 47, 43):
        f = _font("Newsreader-Bold.ttf", size)
        lines = _wrap(draw, text, f, width)
        if len(lines) <= max_lines:
            return f, lines
    lines = lines[:max_lines]
    while draw.textlength(lines[-1] + "…", font=f) > width:
        lines[-1] = lines[-1].rsplit(" ", 1)[0]
    lines[-1] = lines[-1].rstrip(",;:") + "…"
    return f, lines


def draw_card(path, kicker, headline, footer, label=""):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    pad = 72
    d.rectangle([0, 0, W, 10], fill=VIOLET)
    d.text((pad, 52), "UAPdate", font=_font("Newsreader-Bold.ttf", 44), fill=INK)
    tag = _font("Inter-Medium.otf", 22)
    d.text((W - pad, 66), "UFO and UAP news, made simple", font=tag, fill=MUTE, anchor="ra")
    d.line([pad, 124, W - pad, 124], fill=RULE, width=2)
    kf = _font("Inter-Bold.otf", 26)
    d.text((pad, 156), kicker.upper(), font=kf, fill=VIOLET)
    if label:
        lx = pad + d.textlength(kicker.upper(), font=kf) + 22
        lf = _font("Inter-Bold.otf", 21)
        tw = d.textlength(label, font=lf)
        d.rounded_rectangle([lx, 152, lx + tw + 28, 190], radius=19, outline=VIOLET, width=2)
        d.text((lx + 14, 171), label, font=lf, fill=VIOLET, anchor="lm")
    f, lines = _fit(d, headline, W - 2 * pad, 4)
    lh = int(f.size * 1.14)
    y = max(206, 206 + (318 - len(lines) * lh) // 2)  # centred between the kicker and the footer rule
    for line in lines:
        d.text((pad, y), line, font=f, fill=INK); y += lh
    d.line([pad, H - 92, W - pad, H - 92], fill=RULE, width=2)
    ff = _font("Inter-Medium.otf", 24)
    room = W - 2 * pad - 230  # leave space for the address on the right
    while d.textlength(footer, font=ff) > room and " + " in footer:
        footer = footer.rsplit(" + ", 1)[0]
    if d.textlength(footer, font=ff) > room:
        footer = footer[:60].rsplit(" ", 1)[0] + "…"
    d.text((pad, H - 52), footer, font=ff, fill=MUTE, anchor="lm")
    d.text((W - pad, H - 52), "uapdate.com", font=_font("Inter-Bold.otf", 26), fill=INK, anchor="rm")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path)


def _fd(d):
    import datetime
    x = datetime.date.fromisoformat(d)
    return f"{x:%b} {x.day}, {x.year}"


# Each kind of story keeps a plain label on its card, like the posts themselves.
LABELS = {"sightings": "Unverified report", "claims": "Unverified claim"}


def specs(news, explainers, kinds, stories=()):
    yield "site", ("Daily briefing", "The real UFO and UAP news, in plain language, with a source on everything",
                   "News · Podcast summaries · Explainers", "")
    for n in news:
        src = " + ".join(dict.fromkeys(s["n"] for s in n.get("src", [])))
        yield f"news-{n['id']}", (kinds.get(n["k"], "News"), n["h"], f"{_fd(n['d'])} · Source: {src}" if src else _fd(n["d"]),
                                   LABELS.get(n["k"], ""))
    for k, v in explainers.items():
        yield f"ex-{k}", ("Explainer", v["n"], f"Updated {_fd(v['u'])}", "")
    for k, name, footer in stories:
        yield f"story-{k}", ("Running story", f"{name}: who has said what", footer, "")


def make_cards(news, explainers, kinds, stories=()):
    """Draw missing or changed cards; return the set of card names that exist."""
    idx_path = os.path.join(OUT, "index.json")
    idx = json.load(open(idx_path, encoding="utf-8")) if os.path.exists(idx_path) else {}
    try:
        import PIL  # noqa: F401
        can_draw = True
    except ImportError:
        can_draw = False
        print("cards: Pillow is not installed, so no new share cards were drawn (pip install pillow).")
    have, changed = set(), False
    for name, spec in specs(news, explainers, kinds, stories):
        path = os.path.join(OUT, f"{name}.png")
        h = hashlib.sha1(json.dumps([STYLE, spec]).encode()).hexdigest()[:12]
        if can_draw and (idx.get(name) != h or not os.path.exists(path)):
            draw_card(path, *spec); idx[name] = h; changed = True
        if os.path.exists(path):
            have.add(name)
    if changed:
        os.makedirs(OUT, exist_ok=True)
        with open(idx_path, "w", encoding="utf-8") as f:
            json.dump(dict(sorted(idx.items())), f, indent=1); f.write("\n")
    return have


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ROOT)
    news = json.load(open(os.path.join(ROOT, "data", "news.json"), encoding="utf-8"))
    ex_path = os.path.join(ROOT, "data", "explainers.json")
    ex = json.load(open(ex_path, encoding="utf-8")) if os.path.exists(ex_path) else {}
    print(f"{len(make_cards(news, ex, {}))} cards")
