#!/usr/bin/env python3
"""Build UAPdate as static pages from data/episodes.json and data/topics.json.

Run from the repo root after changing either data file:  python3 build.py
Writes index.html, episodes/<slug>/, news/<id>/, shows/, topics/, about/, 404.html, sitemap.xml,
feed.xml, robots.txt, llms.txt and (when site.json names a domain) CNAME.
Standard library only, except share cards (social/cards.py), which need Pillow and are skipped without it.
"""
import json, os, re, shutil, datetime
from html import escape as _esc
from urllib.parse import quote

# site.json holds the settings that change when the site moves or gets analytics:
#   domain: "uapdate.com" once the domain points at GitHub Pages (empty = the github.io address);
#   goatcounter: the GoatCounter site code (e.g. "uapdate"), empty = no analytics tag;
#   google_site_verification: the content of Search Console's HTML-tag verification, empty = none.
CFG = json.load(open("site.json", encoding="utf-8"))
SITE = f"https://{CFG['domain']}" if CFG.get("domain") else CFG["github_pages"]
GC = CFG.get("goatcounter", "")
GSV = CFG.get("google_site_verification", "")
BD_USER = "uapdate"  # Buttondown username for the email signup form; empty hides the form
BD_TAGS = False  # True shows Daily/Weekly checkboxes (Buttondown tags need a paid plan; set the tags in newsletter/config.json too)
NAME = "UAPdate"
TAGLINE = "UFOs and UAP, made simple"
NOTE = (f"{NAME} is independent. News briefs and summaries are our own and do not imply sponsorship or "
        "endorsement by any show. Claims are the speakers' own; we report who said what, and link to the original.")

SH = {  # the order here is the order shows appear on the site
 "area52": dict(ap="https://podcasts.apple.com/us/podcast/debriefed-with-chris-ramsay/id1724258920", c="#1d3557", n="Area52", h="Chris Ramsay",
   d="Long-form interviews, usually two to three hours, on UFO history, whistleblower claims and psychic research. New episodes most Fridays."),
 "aa": dict(ap="https://podcasts.apple.com/us/podcast/american-alchemy/id1771917740", c="#8a5a1c", n="American Alchemy", h="Jesse Michels",
   d="Deep dives into the history of UFOs, secret science and intelligence networks, often built around archival documents and recordings."),
 "ted": dict(ap="https://podcasts.apple.com/us/podcast/third-eye-drops/id1091861630", c="#5326c9", n="Third Eye Drops", h="Michael Phillip",
   d="Conversations on consciousness, altered states and the stranger edges of the UFO topic, often with academics."),
 "weap": dict(ap="https://podcasts.apple.com/us/podcast/weaponized-with-jeremy-corbell-george-knapp/id1664299388", c="#a4161a", n="Weaponized", h="Jeremy Corbell & George Knapp",
   d="Investigative show from two longtime UFO journalists, focused on whistleblowers, footage and government records."),
 "rc": dict(ap="https://podcasts.apple.com/us/podcast/reality-check-with-ross-coulthart/id1837783062", c="#0f6e6b", n="Reality Check", h="Ross Coulthart",
   d="NewsNation's UAP show from investigative journalist Ross Coulthart: interviews, reporting and listener Q&As on disclosure and whistleblower claims."),
 "tup": dict(ap="https://podcasts.apple.com/us/podcast/that-ufo-podcast/id1511121397", c="#c2410c", n="That UFO Podcast", h="Andy McGrillen",
   d="UK-based show with several episodes a week: long interviews with researchers and witnesses, plus regular UFO news roundups and panel discussions."),
 "sits": dict(ap="https://podcasts.apple.com/us/podcast/somewhere-in-the-skies/id1227858637", c="#3a5a40", n="Somewhere in the Skies", h="Ryan Sprague",
   d="Long-running show from author Ryan Sprague: interviews on UFO cases and the disclosure debate, plus storytelling episodes on classic encounters.")
}
EM = {
 "area52": '<circle cx="100" cy="100" r="70" fill="none" stroke="#fff" stroke-width="6"/><path d="M100 48 L150 138 H50 Z" fill="none" stroke="#fff" stroke-width="6"/><circle cx="100" cy="108" r="10" fill="#fff"/>',
 "aa": '<circle cx="100" cy="100" r="72" fill="none" stroke="#fff" stroke-width="5"/><path d="M100 30 L161 136 H39 Z" fill="none" stroke="#fff" stroke-width="5"/><rect x="58" y="58" width="84" height="84" fill="none" stroke="#fff" stroke-width="5"/><circle cx="100" cy="112" r="26" fill="none" stroke="#fff" stroke-width="5"/>',
 "ted": '<path d="M24 100 Q100 30 176 100 Q100 170 24 100 Z" fill="none" stroke="#fff" stroke-width="6"/><circle cx="100" cy="100" r="28" fill="none" stroke="#fff" stroke-width="6"/><circle cx="100" cy="100" r="11" fill="#fff"/><path d="M100 150 q-10 18 0 30 q10-12 0-30z" fill="#fff"/>',
 "weap": '<circle cx="100" cy="100" r="64" fill="none" stroke="#fff" stroke-width="6"/><circle cx="100" cy="100" r="30" fill="none" stroke="#fff" stroke-width="6"/><path d="M100 14 V64 M100 136 V186 M14 100 H64 M136 100 H186" stroke="#fff" stroke-width="6"/>',
 "rc": '<circle cx="86" cy="86" r="52" fill="none" stroke="#fff" stroke-width="6"/><path d="M124 124 L172 172" stroke="#fff" stroke-width="12" stroke-linecap="round"/><path d="M62 88 l16 16 l32 -36" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>',
 "tup": '<circle cx="100" cy="100" r="16" fill="#fff"/><path d="M66 66 a48 48 0 0 0 0 68 M134 66 a48 48 0 0 1 0 68 M42 42 a82 82 0 0 0 0 116 M158 42 a82 82 0 0 1 0 116" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round"/>',
 "sits": '<path d="M120 40 a62 62 0 1 0 40 104 a50 50 0 1 1 -40 -104 z" fill="none" stroke="#fff" stroke-width="6" stroke-linejoin="round"/><circle cx="150" cy="60" r="6" fill="#fff"/><circle cx="168" cy="96" r="4" fill="#fff"/><circle cx="58" cy="44" r="4" fill="#fff"/>'
}

def _join(names): return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)
SHOW_LIST = _join([v["n"] for v in SH.values()])

import hashlib
CSSV = hashlib.sha1(open("assets/site.css", "rb").read()).hexdigest()[:8]  # cache-buster for the stylesheet
def esc(s): return _esc(str(s), quote=True)
def fd(d):
    x = datetime.date.fromisoformat(d); return f"{x:%b} {x.day}, {x.year}"
def ln(m): return f"{m//60}h {m%60}m" if m >= 60 else f"{m}m"
def plural(n, w): return f"{n} {w}{'' if n == 1 else 's'}"
def yt_url(e): return f"https://www.youtube.com/watch?v={quote(e['yt'])}"
def short(s, n=158):
    return s if len(s) <= n else s[:n-1].rsplit(" ", 1)[0] + "…"

EP = json.load(open("data/episodes.json", encoding="utf-8"))
TP = json.load(open("data/topics.json", encoding="utf-8"))
GU = json.load(open("data/guests.json", encoding="utf-8"))
TH = json.load(open("data/threads.json", encoding="utf-8")) if os.path.exists("data/threads.json") else {}
# Evidence levels for what an episode says about a thread, weakest to strongest.
EV = {"claim": "Unsourced claim", "secondhand": "Secondhand account", "firsthand": "Firsthand account",
      "documents": "Documents cited", "official": "Official record", "disputed": "Disputed"}
EV_RANK = ["claim", "secondhand", "firsthand", "documents", "official"]
EP.sort(key=lambda e: e["d"], reverse=True)

# Sanity checks: slugs unique and URL-safe, show and topic keys known.
seen = set()
for e in EP:
    s = e["s"]
    assert s and all(c.islower() or c.isdigit() or c == "-" for c in s), f"bad slug {s!r}"
    assert s not in seen, f"duplicate slug {s!r}"; seen.add(s)
    assert e["sh"] in SH, f"unknown show {e['sh']!r} in {s}"
    for t in e["t"]: assert t in TP, f"unknown topic {t!r} in {s}"
    assert not e.get("img") or str(e["img"]).startswith("https://"), f"img must be an https URL in {s}"
    assert isinstance(e.get("gs"), list), f"missing gs list in {s}"
    for k in e["gs"]: assert k in GU, f"unknown guest {k!r} in {s}"
    for c in e.setdefault("cl", []):
        assert c.get("th") in TH, f"unknown thread {c.get('th')!r} in {s}"
        assert c.get("ev") in EV, f"unknown evidence level {c.get('ev')!r} in {s}"
        assert c.get("x") and c.get("who"), f"thread mention missing x or who in {s}"
for k in TH:
    assert k and all(c.islower() or c.isdigit() or c == "-" for c in k), f"bad thread key {k!r}"
for k in GU:
    assert k and all(c.islower() or c.isdigit() or c == "-" for c in k), f"bad guest key {k!r}"

def topic_eps(k): return [e for e in EP if k in e["t"]]
def guest_eps(k): return [e for e in EP if k in e["gs"]]
def mentions(k):
    """(episode, mention) pairs for a thread, oldest first."""
    return sorted(((e, c) for e in EP for c in e["cl"] if c["th"] == k), key=lambda p: p[0]["d"])
def status(k):
    m = mentions(k); evs = [c["ev"] for _, c in m]
    best = max((v for v in evs if v in EV_RANK), key=EV_RANK.index, default="claim")
    return best, "disputed" in evs
def ev_badge(v): return f'<span class="ev ev-{v}">{EV[v]}</span>'
def th_shows(k): return list(dict.fromkeys(SH[e["sh"]]["n"] for e, _ in mentions(k)))
def th_last(k): return max((e["d"] for e, _ in mentions(k)), default="")
# ---------- news ----------
NW = json.load(open("data/news.json", encoding="utf-8")) if os.path.exists("data/news.json") else []
KD = {"congress": "Congress", "records": "Records", "sightings": "Sightings", "claims": "Claims",
      "international": "International", "science": "Science"}
_ids = set()
for n in NW:
    assert n.get("id") and n["id"] not in _ids, f"missing or duplicate news id {n.get('id')!r}"
    assert all(c.islower() or c.isdigit() or c == "-" for c in n["id"]), f"news id must be lowercase letters, digits and hyphens: {n['id']!r}"
    _ids.add(n["id"])
    datetime.date.fromisoformat(n["d"])
    assert n.get("h") and n.get("x"), f"news {n['id']} needs a headline and summary"
    assert n.get("k") in KD, f"unknown news kind {n.get('k')!r} in {n['id']}"
    assert n.get("src") and all(x.get("n") and x.get("u", "").startswith("https://") for x in n["src"]), f"news {n['id']} needs https sources"
    for t in n.get("th", []): assert t in TH, f"unknown thread {t!r} in news {n['id']}"
    for t in n.get("t", []): assert t in TP, f"unknown topic {t!r} in news {n['id']}"
    # Full-article format (Dec 2026, see NEWS_GUIDE.md): key takeaways (tk), one optional short quote (q)
    # and connection notes (cn), one per thread. Briefs without tk keep the older one-paragraph layout.
    if "tk" in n: assert isinstance(n["tk"], list) and 2 <= len(n["tk"]) <= 4 and all(isinstance(x, str) and x for x in n["tk"]), f"news {n['id']}: tk needs 2 to 4 takeaways"
    if "q" in n: assert isinstance(n["q"], list) and len(n["q"]) == 2 and all(n["q"]) and len(n["q"][0].split()) <= 15, f"news {n['id']}: q is [quote of 15 words or fewer, who said it]"
    for c in n.get("cn", []):
        assert c.get("th") in n.get("th", []) and c.get("x"), f"news {n['id']}: each cn entry needs x and a th from the brief's own th list"
        assert c.get("ev", "secondhand") in EV, f"news {n['id']}: unknown evidence level {c.get('ev')!r}"
NW.sort(key=lambda n: n["d"], reverse=True)
def news_on(th): return [n for n in NW if th in n.get("th", [])]
def topic_news(k): return [n for n in NW if k in n.get("t", [])]
# AI illustrations (assets/illos/news-<id>.jpg, made by .github/scripts/news_illustrations.py in GitHub Actions).
# A brief without one shows as text.
def illo(n, P, cls="nimg", eager=False):
    if not os.path.exists(f"assets/illos/news-{n['id']}.jpg"): return ""
    return (f'<span class="pic {cls}"><img src="{P}assets/illos/news-{n["id"]}.jpg" alt="" width="1280" height="720"'
            f'{"" if eager else " loading=\"lazy\""}><span class="cr">AI illustration</span></span>')
def news_conns(n, P):
    """The Connections section of a full-format brief: for each of its threads, our note on how this story
    fits, the podcast episodes that discussed that thread and the other briefs on it."""
    notes = {c["th"]: c for c in n.get("cn", [])}
    items = ""
    for k in n.get("th", []):
        c = notes.get(k, {})
        eps = sorted(mentions(k), key=lambda p: p[0]["d"], reverse=True)
        others = [m for m in news_on(k) if m is not n]
        if not (c or eps or others): continue
        ol = "".join(f'<li><span class="sd" style="background:{SH[e["sh"]]["c"]}"></span><a href="{P}episodes/{e["s"]}/">{esc(SH[e["sh"]]["n"])}, {fd(e["d"])}</a>: {esc(oc["x"])}</li>' for e, oc in eps)
        nl = "".join(f'<li><a href="{P}news/{m["id"]}/">{esc(m["h"])}</a> <span class="meta">{fd(m["d"])}</span></li>' for m in others)
        items += (f'<div class="cn"><div class="cnh"><b>{story_link(k, P)}</b>{ev_badge(c["ev"]) if c.get("ev") else ""}</div>'
                  + (f'<p>{esc(c["x"])}</p>' if c else "")
                  + (f'<div class="also">Discussed on podcasts:</div><ul>{ol}</ul>' if ol else "")
                  + (f'<div class="also">In the news:</div><ul>{nl}</ul>' if nl else "") + "</div>")
    if not items: return ""
    return f'<section class="conns"><h2>Connections</h2><p class="meta">How this story fits with what has come before.</p>{items}</section>'
def news_item(n, P, eps=True, solo=False):
    srcs = " · ".join(f'<a href="{esc(x["u"])}" rel="noopener">{esc(x["n"])}</a>' for x in n["src"])
    if solo and n.get("tk"):
        q = n.get("q")
        return (f'<article class="ni nfull" id="{esc(n["id"])}">{illo(n, P, "nhero", eager=True)}<div class="nk">{KD[n["k"]]} · {fd(n["d"])}</div>'
                f'<h1>{esc(n["h"])}</h1><p class="dek">{esc(n["x"])}</p>'
                f'<section class="kt"><h2>Key takeaways</h2><ul>' + "".join(f"<li>{esc(x)}</li>" for x in n["tk"]) + "</ul></section>"
                + (f'<blockquote class="pq"><p>“{esc(q[0])}”</p><cite>{esc(q[1])}</cite></blockquote>' if q else "")
                + f'<div class="nsrc">Source: {srcs}. Read the full story there.</div>{news_conns(n, P)}</article>')
    rel = ""
    if eps:
        seen = []
        for t in n.get("th", []):
            for e, _ in mentions(t):
                if e not in seen: seen.append(e)
        if seen:
            rel = ('<div class="nrel">Discussed on: ' + ", ".join(
                f'<a href="{P}episodes/{e["s"]}/">{esc(SH[e["sh"]]["n"])}, {fd(e["d"])}</a>' for e in seen) + "</div>")
    pic = illo(n, P, "nhero" if solo else "nimg", eager=solo)
    if pic and not solo: pic = f'<a href="{P}news/{n["id"]}/" tabindex="-1" aria-hidden="true">{pic}</a>'
    return (f'<article class="ni" id="{esc(n["id"])}">{pic}<div class="nk">{KD[n["k"]]} · {fd(n["d"])}</div>'
            + (f'<h1>{esc(n["h"])}</h1>' if solo else f'<h3><a href="{P}news/{n["id"]}/">{esc(n["h"])}</a></h3>') + f'<p>{esc(n["x"])}</p><div class="nsrc">Source: {srcs}</div>{rel}</article>')

# ---------- explainers ----------
# Evergreen pages on the big recurring stories (data/explainers.json). Each one names the topics (t) and
# threads (th) it covers; the pages pull in matching news briefs and podcast episodes automatically.
EX = json.load(open("data/explainers.json", encoding="utf-8")) if os.path.exists("data/explainers.json") else {}

# ---------- people ----------
# Optional "st" on a person, explainer or news brief is its search title: the <title> Google shows,
# written around what people search for. The on-page heading stays "n"/"h".
# data/guests.json lists everyone with a people page: podcast guests, and people our episodes and news talk about.
# n name, d one neutral sentence on their part in the story, optional m (other names they go by in our text, e.g. a
# surname), ex (an explainer that is their page), sh (a show they host: its episodes are theirs, not mentions).
_TITLE = re.compile(r"^(?:Rep|Sen|Dr|Gen|Adm|Col|Lt|Cmdr|Maj|Capt|Prof)\.\s+")
for k, v in GU.items():
    assert v.get("n") and v.get("d"), f"person {k} needs n and d"
    assert all(isinstance(x, str) and x for x in v.get("m", [])), f"person {k}: m is a list of names"
    assert not v.get("ex") or v["ex"] in EX, f"person {k}: unknown explainer {v.get('ex')!r}"
    assert not v.get("sh") or v["sh"] in SH, f"person {k}: unknown show {v.get('sh')!r}"
PRX = {k: re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(x) for x in [_TITLE.sub("", v["n"])] + v.get("m", [])) + r")(?!\w)")
       for k, v in GU.items()}
def _sents(o):
    out = [o.get("h", ""), o.get("dk", ""), o.get("x", "")] + o.get("tk", [])
    for p in o.get("p", []): out += re.split(r"(?<=[.!?])\s+(?=[A-Z\u201c\"])", p)
    out += [c["x"] for c in o.get("cl", []) + o.get("cn", [])]
    return list(dict.fromkeys(x for x in out if x))
def said(k, o): return [x for x in _sents(o) if PRX[k].search(x)]
PEP = {k: [(e, said(k, e)) for e in EP if k not in e["gs"] and e["sh"] != GU[k].get("sh") and said(k, e)] for k in GU}
PNW = {k: [(n, said(k, n)) for n in NW if said(k, n)] for k in GU}
def p_count(k): return len(guest_eps(k)) + len(PEP[k]) + len(PNW[k])
# listed once they're a guest or come up at least once; someone with an explainer links there instead of a page
PLIVE = sorted((k for k in GU if p_count(k)), key=lambda k: (-p_count(k), _TITLE.sub("", GU[k]["n"]).split()[-1].lower()))
PPAGE = [k for k in PLIVE if not GU[k].get("ex")]
# photos (data/photos.json, found by .github/scripts/people_photos.py); people without one get their initials
PH = json.load(open("data/photos.json", encoding="utf-8")) if os.path.exists("data/photos.json") else {}
PH = {k: v for k, v in PH.items() if os.path.exists(v["f"])}
def initials(k):
    w = [x for x in re.sub(r"\band\b", "", _TITLE.sub("", GU[k]["n"])).split() if x[:1].isalpha()]
    return (w[0][0] + w[-1][0]).upper() if len(w) > 1 else w[0][:2].upper()
def avatar(k, P, cls="av"):
    if k in PH: return f'<img class="{cls}" src="{P}{PH[k]["f"]}" alt="{esc(GU[k]["n"])}" width="320" height="320" loading="lazy">'
    return f'<span class="{cls} avi" aria-hidden="true">{initials(k)}</span>'
def credit(k):
    v = PH[k]; lic = f'<a href="{esc(v["licu"])}" rel="noopener license">{esc(v["lic"])}</a>' if v.get("licu") else esc(v["lic"])
    return f'<div class="pcred">Photo: <a href="{esc(v["src"])}" rel="noopener">{esc(v["by"])}</a> · {lic}, via Wikimedia Commons</div>'
def p_url(k, P): return f'{P}explainers/{GU[k]["ex"]}/' if GU[k].get("ex") else f"{P}people/{k}/"
def people_in(o): return [k for k in PLIVE if k in o.get("gs", []) or said(k, o)]
def people_box(o, P, title="People in this story"):
    ks = people_in(o)
    return (f'<div class="box"><h3>{title}</h3><ul>' + "".join(f'<li><a href="{p_url(k, P)}">{esc(GU[k]["n"])}</a></li>' for k in ks) + "</ul></div>") if ks else ""

# share cards: the picture a link shows on X, Bluesky, Facebook and in messages (social/cards.py)
from social.cards import make_cards
# a public "story" page for each running thread with at least two mentions or news briefs
def th_news_last(k): return max([th_last(k)] + [n["d"] for n in news_on(k)])
STORIES = sorted((k for k in TH if len(mentions(k)) + len(news_on(k)) >= 2), key=th_news_last, reverse=True)
def story_footer(k):
    m, shs = mentions(k), th_shows(k)
    bits = [plural(len(m), "podcast mention")] if m else []
    if len(shs) > 1: bits[-1] += f" on {len(shs)} shows"
    if news_on(k): bits.append(plural(len(news_on(k)), "news brief"))
    return " · ".join(bits + [f"updated {fd(th_news_last(k))}"])
CARDS = make_cards(NW, EX, KD, [(k, TH[k]["n"], story_footer(k)) for k in STORIES])
def share(url, title, P=""):
    """Share links for a page: no scripts or trackers, just each network's own share address."""
    u, t = quote(url, safe=""), quote(title, safe="")
    links = [("X", f"https://x.com/intent/post?text={t}&url={u}"),
             ("Bluesky", f"https://bsky.app/intent/compose?text={quote(title + ' ' + url, safe='')}"),
             ("Reddit", f"https://www.reddit.com/submit?url={u}&title={t}"),
             ("Facebook", f"https://www.facebook.com/sharer/sharer.php?u={u}")]
    return ('<div class="share"><span>Share:</span>' + "".join(f'<a href="{esc(h)}" target="_blank" rel="noopener">{n}</a>' for n, h in links)
            + '</div>')
def card_url(name): return f"{SITE}/assets/cards/{name}.png" if name in CARDS else None
def xd(d):
    """Explainer timeline dates may be YYYY, YYYY-MM or YYYY-MM-DD."""
    if len(d) == 4: return d
    if len(d) == 7: x = datetime.date.fromisoformat(d + "-01"); return f"{x:%b} {x.year}"
    return fd(d)
for k, v in EX.items():
    assert k and all(c.islower() or c.isdigit() or c == "-" for c in k), f"bad explainer key {k!r}"
    for f in ("n", "s", "q", "dk", "u", "sec", "faq", "src"): assert v.get(f), f"explainer {k} needs {f}"
    datetime.date.fromisoformat(v["u"])
    for x in v.get("tl", []): xd(x["d"]); assert x.get("x"), f"timeline entry without text in explainer {k}"
    assert all(x.get("n") and x.get("u", "").startswith("https://") for x in v["src"]), f"explainer {k} needs https sources"
    for t in v.get("t", []): assert t in TP, f"unknown topic {t!r} in explainer {k}"
    for t in v.get("th", []): assert t in TH, f"unknown thread {t!r} in explainer {k}"
    for t in v.get("ex", []): assert t in EX and t != k, f"unknown related explainer {t!r} in {k}"
def ex_for(topics=(), threads=()):
    """Explainers that share a thread (first) or a topic with the given lists."""
    by_th = [k for k, v in EX.items() if set(v.get("th", [])) & set(threads)]
    return by_th + [k for k, v in EX.items() if k not in by_th and set(v.get("t", [])) & set(topics)]
def ex_box(keys, P, title="Explainers"):
    if not keys: return ""
    return (f'<div class="box"><h3>{title}</h3><ul>' + "".join(
        f'<li><a href="{P}explainers/{k}/">{esc(EX[k]["s"])}</a><div class="meta">{esc(EX[k]["q"])}</div></li>' for k in keys) + "</ul></div>")
def ex_eps(k):
    v = EX[k]; th = set(v.get("th", [])); t = set(v.get("t", []))
    a = [e for e in EP if th & {c["th"] for c in e["cl"]}]
    return a + [e for e in EP if e not in a and t & set(e["t"])]
def ex_news(k):
    v = EX[k]; th = set(v.get("th", [])); t = set(v.get("t", []))
    return [n for n in NW if th & set(n.get("th", [])) or t & set(n.get("t", []))]

TLIVE = sorted((k for k in TH if mentions(k)), key=lambda k: (th_last(k), len(mentions(k))), reverse=True)
def th_card(k, P):
    v = TH[k]; m = mentions(k); best, disp = status(k); shs = th_shows(k)
    cross = ' <span class="xs">Across shows</span>' if len(shs) > 1 else ""
    return (f'<a class="card thc" href="{P}stories/{k}/"><div class="in"><div class="kick">Running story{cross}</div><h3>{esc(v["n"])}</h3><p>{esc(v["d"])}</p>'
            f'<div>{ev_badge(best)}{ev_badge("disputed") if disp else ""}</div>'
            f'<div class="meta">{plural(len(m), "mention")} · {esc(", ".join(shs))} · updated {fd(th_news_last(k))}</div></div></a>')
def story_link(k, P):
    return f'<a href="{P}stories/{k}/">{esc(TH[k]["n"])}</a>' if k in STORIES else esc(TH[k]["n"])

def with_guests(e, P):
    """The episode's guest line, with each listed guest linked to their page."""
    if not e["gs"]: return esc(e["g"])
    return ", ".join(f'<a href="{P}people/{k}/">{esc(GU[k]["n"])}</a>' for k in e["gs"])

# ---------- page parts (P = relative prefix back to the site root) ----------
def cover(e, P, big=False, play=False):
    s = SH[e["sh"]]; yt = e.get("yt")
    img = ""
    if yt:
        q = "maxresdefault" if big else "hqdefault"
        img = (f'<img class="th" alt="" loading="{"eager" if big else "lazy"}" src="https://i.ytimg.com/vi/{quote(yt)}/{q}.jpg" '
               "onerror=\"if(!this.dataset.f){this.dataset.f=1;this.src=this.src.replace('maxresdefault','hqdefault')}"
               "else{this.parentNode.classList.remove('yt');this.remove()}\">")
    art = e.get("img") if not yt else None
    if art:  # square podcast artwork, shown as a tile on the show-colored cover
        img = (f'<img class="art" alt="" loading="{"eager" if big else "lazy"}" src="{esc(art)}" '
               "onerror=\"this.parentNode.classList.remove('has-art');this.remove()\">")
    pl = ('<span class="pl" aria-hidden="true"><svg width="22" height="22" viewBox="0 0 24 24"><path d="M7 4l14 8-14 8z" fill="#fff"/></svg></span>'
          if play and yt else "")
    return (f'<div class="cov{" big" if big else ""}{" yt" if yt else ""}{" has-art" if art else ""}" style="background:linear-gradient(135deg,{s["c"]},{s["c"]}cc)">'
            f'{img}{pl}<svg class="em" viewBox="0 0 200 200" aria-hidden="true">{EM[e["sh"]]}</svg>'
            f'<span class="du">{ln(e["m"])}</span><span class="sn">{esc(s["n"])}</span><span class="gn">{esc(e["g"])}</span></div>')

def tags(e, P):
    return '<div class="tags">' + "".join(f'<a href="{P}topics/{t}/">{esc(TP[t]["n"])}</a>' for t in e["t"]) + "</div>"

def card(e, P, data=False):
    u = f'{P}episodes/{e["s"]}/'
    attrs = ""
    if data:
        hay = " ".join([e["h"], e["o"], e["g"], SH[e["sh"]]["n"], *e["p"], *e["tk"], *[TP[t]["n"] for t in e["t"]], *[GU[k]["n"] for k in e["gs"]]]).lower()
        attrs = f' data-sh="{e["sh"]}" data-q="{esc(hay)}"'
    return (f'<article class="card"{attrs}><a class="cv" href="{u}" aria-label="{esc(e["h"])}">{cover(e, P)}</a><div class="in">'
            f'<h3><a href="{u}">{esc(e["h"])}</a></h3><p>{esc(e["dk"])}</p><div class="meta">{esc(SH[e["sh"]]["n"])} · {fd(e["d"])}</div>{tags(e, P)}</div></article>')

def grid(lst, P): return '<div class="list">' + "".join(card(e, P) for e in lst) + "</div>"

SUB_COPY = {  # where a signup box sits: (heading, line under it)
    "foot": ("Get UAPdate by email", "The day's UFO and UAP news each morning, and a roundup of new podcast episodes every Sunday. Free, and you can unsubscribe anytime."),
    "top": ("The day's UAP news, in your inbox", "One short email each morning, plus new podcast episodes on Sundays. Free."),
    "news": ("Get the day's UAP news by email", "Stories like this one each morning, plus a roundup of new podcast episodes every Sunday. Free, and you can unsubscribe anytime."),
    "ep": ("Get new episodes summarized by email", "A roundup of new UFO and UAP podcast episodes every Sunday, plus the day's news each morning. Free, and you can unsubscribe anytime."),
    "ex": ("Follow this story by email", "The day's UFO and UAP news each morning, so you see when this story moves, plus new podcast episodes every Sunday. Free, and you can unsubscribe anytime."),
}
def signup(P, kind="foot"):
    """Buttondown signup form. kind: foot (bottom of every page), top (compact, homepage), news/ep/ex (after an article)."""
    if not BD_USER: return ""
    h, p = SUB_COPY[kind]
    cls = {"foot": "sub w", "top": "sub subtop"}.get(kind, "sub subart")
    hl = "h3" if kind == "top" else "h2"
    return (f'<section class="{cls}" aria-labelledby="sub-h-{kind}"><div><{hl} id="sub-h-{kind}">{esc(h)}</{hl}>'
            f'<p>{esc(p)}</p></div>'
            f'<form action="https://buttondown.com/api/emails/embed-subscribe/{esc(BD_USER)}" method="post" target="_blank">'
            f'<div class="subrow"><label class="vh" for="sub-e-{kind}">Email address</label>'
            f'<input id="sub-e-{kind}" type="email" name="email" placeholder="you@example.com" autocomplete="email" required>'
            f'<button type="submit">Subscribe</button></div>'
            + (f'<fieldset><legend class="vh">Which emails</legend>'
            f'<label><input type="checkbox" name="tag" value="daily" checked> Daily news</label>'
            f'<label><input type="checkbox" name="tag" value="weekly" checked> Weekly podcasts</label></fieldset>' if BD_TAGS else "") +
            f'<input type="hidden" name="embed" value="1"></form></section>')

# the logo: three lights in a triangle, beside the "UAPdate" wordmark (UAP + update)
LOGO = ('<svg class="mk" viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="9" r="5.2"/><circle cx="8.5" cy="29" r="5.2"/>'
        '<circle cx="31.5" cy="29" r="5.2"/></svg>')
def page(path, title, desc, body, nav="", P="", og_image=None, og_type="website", jsonld=None, extra="", foot_sub=True):
    # foot_sub=False on article pages, which carry their own signup right after the article
    canon = f"{SITE}/{path}"
    cur = ' aria-current="page"'
    navs = [("news/", "News", "news"), ("podcasts/", "Podcasts", "podcasts"), ("people/", "People", "people"), ("explainers/", "Explainers", "explainers")]
    navhtml = "".join(f'<a href="{P}{u}"{cur if k == nav else ""}>{n}</a>' for u, n, k in navs)
    navhtml += (f'<a class="srch" href="{P}search/"{cur if nav == "search" else ""} aria-label="Search">'
                '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/></svg>'
                '<span class="srl">Search</span></a>')
    fnav = "".join(f'<a href="{P}{u}">{n}</a>' for u, n in [("topics/", "Trending"), ("stories/", "Running stories"), ("shows/", "Shows"), ("about/", "About"), ("search/", "Search"), ("feed.xml", "RSS")])
    og_image = og_image or card_url("site")
    og = f'<meta property="og:image" content="{esc(og_image)}">\n<meta name="twitter:card" content="summary_large_image">\n' if og_image else '<meta name="twitter:card" content="summary">\n'
    ld = ""
    if jsonld:
        ld = '<script type="application/ld+json">' + json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/") + "</script>\n"
    gsv = f'<meta name="google-site-verification" content="{esc(GSV)}">\n' if GSV else ""
    gc = (f'<script data-goatcounter="https://{esc(GC)}.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>\n'
          if GC and not path.startswith("404") else "")
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canon)}">
<meta property="og:site_name" content="{NAME}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canon)}">
{og}{ld}{gsv}<link rel="alternate" type="application/rss+xml" title="{NAME}" href="{SITE}/feed.xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,500;6..72,700&family=Inter:wght@400;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{P}assets/site.css?v={CSSV}">
<link rel="icon" href="{P}assets/icon.svg" type="image/svg+xml">
</head>
<body>
<header class="top"><div class="w">
  <a class="logo" href="{P or './'}" aria-label="{NAME} home">{LOGO}<span class="lt"><span class="wm">UAP<b>date</b></span><small>{TAGLINE}</small></span></a>
  <nav>{navhtml}</nav>
</div></header>
<main id="app" class="w">
{body}
</main>
{signup(P) if foot_sub else ""}<footer class="foot"><div class="w"><nav class="fnav" aria-label="More">{fnav}</nav>{esc(NOTE)}</div></footer>
{extra}{gc}</body>
</html>
"""
    out = path if path.endswith(".html") else os.path.join(path, "index.html")
    if os.path.dirname(out): os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write(html)

# ---------- clean generated folders ----------
for d in ("episodes", "shows", "topics", "guests", "people", "threads", "news", "podcasts", "about", "explainers", "search"):
    shutil.rmtree(d, ignore_errors=True)

# ---------- podcasts (all episodes, searchable) ----------
P = "../"
chips = "".join(f'<button class="chip" data-f="{k}" aria-pressed="{"true" if k == "all" else "false"}">{esc(n)}</button>'
                for k, n in [("all", "All shows")] + [(k, v["n"]) for k, v in SH.items()])
pods = f"""<section class="pg" style="max-width:none"><h1>Podcasts</h1><p style="max-width:68ch">Plain-language summaries of new episodes from {esc(SHOW_LIST)}: the key takeaways, who said what, and links to listen.</p></section>
<div class="bar"><input type="search" id="q" placeholder="Search episodes, guests, topics" aria-label="Search episodes">{chips}</div>
<div class="feed" id="feed">{"".join(card(e, P, True) for e in EP)}</div><p class="empty" id="none" hidden>No episodes match that search.</p>"""
pods_js = """<script>
(()=>{let f='all',q='';const cards=[...document.querySelectorAll('#feed .card')],none=document.getElementById('none');
const draw=()=>{const s=q.trim().toLowerCase();let n=0;cards.forEach(c=>{const ok=(f==='all'||c.dataset.sh===f)&&(!s||c.dataset.q.includes(s));c.hidden=!ok;if(ok)n++});none.hidden=n>0};
document.getElementById('q').addEventListener('input',e=>{q=e.target.value;draw()});
document.querySelectorAll('.chip').forEach(b=>b.onclick=()=>{f=b.dataset.f;document.querySelectorAll('.chip').forEach(c=>c.setAttribute('aria-pressed',c===b));draw()});
})();
</script>
"""
page("podcasts/", f"UFO and UAP podcast summaries | {NAME}",
     f"Searchable plain-language summaries of every episode we cover from {SHOW_LIST}.", pods, "podcasts", P, extra=pods_js)

# ---------- episodes ----------
P = "../../"
for e in EP:
    S = SH[e["sh"]]; more = [x for x in EP if x["sh"] == e["sh"] and x is not e]
    listen = ""
    if e.get("yt"): listen += f'<a class="go" href="{yt_url(e)}">Watch on YouTube</a>'
    if e.get("link"): listen += f'<a class="go{" alt" if e.get("yt") else ""}" href="{esc(e["link"])}">Episode page</a>'
    listen += f'<a class="go alt" href="{S["ap"]}">Apple Podcasts</a><a class="go alt" href="https://open.spotify.com/search/{quote(S["n"])}/podcasts">Spotify</a>'
    cov = f'<a href="{yt_url(e)}" aria-label="Watch on YouTube" style="display:block">{cover(e, P, True, True)}</a>' if e.get("yt") else cover(e, P, True)
    quote_html = f'<blockquote class="pq"><p>“{esc(e["q"][0])}”</p><cite>{esc(e["q"][1])}</cite></blockquote>' if e.get("q") else ""
    tlist = "".join(f'<li><a href="{P}topics/{t}/">{esc(TP[t]["n"])}</a> <span class="meta">· {plural(len(topic_eps(t)), "episode")}</span></li>' for t in e["t"])
    mlist = "".join(f'<li><a href="{P}episodes/{x["s"]}/">{esc(x["h"])}</a><div class="meta">{fd(x["d"])}</div></li>' for x in more) or '<li class="meta">More episodes coming soon.</li>'
    conn = ""
    if e["cl"]:
        items = ""
        for c in e["cl"]:
            other = [(x, oc) for x, oc in mentions(c["th"]) if x is not e]
            ol = "".join(f'<li><span class="sd" style="background:{SH[x["sh"]]["c"]}"></span><a href="{P}episodes/{x["s"]}/">{esc(SH[x["sh"]]["n"])}, {fd(x["d"])}</a>: {esc(oc["x"])}</li>' for x, oc in other)
            items += (f'<div class="cn"><div class="cnh"><b>{story_link(c["th"], P)}</b>{ev_badge(c["ev"])}</div>'
                      f'<p>{esc(c["x"])}</p>' + (f'<div class="also">Also discussed:</div><ul>{ol}</ul>' if ol else '<div class="also">Not yet discussed on other shows.</div>')
                      + (f'<div class="also">In the news:</div><ul>' + "".join(f'<li><a href="{P}news/{n["id"]}/">{esc(n["h"])}</a> <span class="meta">{fd(n["d"])}</span></li>' for n in news_on(c["th"])) + '</ul>' if news_on(c["th"]) else '') + '</div>')
        conn = f'<section class="conns"><h2>Connections</h2><p class="meta">Storylines in this episode, and where else they have come up.</p>{items}</section>'
    gboxes = ""
    for k in e["gs"]:
        other = [x for x in guest_eps(k) if x is not e]
        if other:
            gboxes += f'<div class="box"><h3>More with {esc(GU[k]["n"])}</h3><ul>' + "".join(f'<li><a href="{P}episodes/{x["s"]}/">{esc(x["h"])}</a><div class="meta">{esc(SH[x["sh"]]["n"])} · {fd(x["d"])}</div></li>' for x in other) + "</ul></div>"
    body = f"""<article class="ep"><div>{cov}<div class="kick" style="margin-top:18px"><a href="{P}shows/{e["sh"]}/">{esc(S["n"])}</a> · {esc(S["h"])}</div><h1>{esc(e["h"])}</h1>
<p class="dek">{esc(e["dk"])}</p>
<div class="orig">{fd(e["d"])} · {ln(e["m"])} · with {with_guests(e, P)}<br>Episode title: "{esc(e["o"])}"</div>
<div class="listen">{listen}</div>
<section class="kt"><h2>Key takeaways</h2><ul>{"".join(f"<li>{esc(x)}</li>" for x in e["tk"])}</ul></section>
{quote_html}
{conn}<h2>The fuller story</h2><div class="body">{"".join(f"<p>{esc(x)}</p>" for x in e["p"])}</div>
<p class="src">Summarized from the full episode transcript. {esc(NOTE)}</p>{signup(P, "ep")}</div>
<aside><div class="box"><h3>Topics</h3><ul>{tlist}</ul></div>
{ex_box(ex_for(e["t"], [c["th"] for c in e["cl"]])[:3], P, "Background")}{people_box(e, P, "People in this episode")}<div class="box"><h3>More from {esc(S["n"])}</h3><ul>{mlist}</ul></div>{gboxes}</aside></article>"""
    url = f"{SITE}/episodes/{e['s']}/"
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": e["h"], "description": e["dk"],
          "datePublished": e["d"], "url": url, "publisher": {"@type": "Organization", "name": NAME},
          "about": {"@type": "PodcastEpisode", "name": e["o"], "datePublished": e["d"],
                    "partOfSeries": {"@type": "PodcastSeries", "name": S["n"]},
                    **({"url": yt_url(e)} if e.get("yt") else {})}}
    if e.get("yt"): ld["image"] = f"https://i.ytimg.com/vi/{quote(e['yt'])}/hqdefault.jpg"
    elif e.get("img"): ld["image"] = e["img"]
    page(f"episodes/{e['s']}/", f"{e['h']} ({S['n']}) | {NAME}",
         short(f"{e['dk']} {S['n']} episode summary, {fd(e['d'])}."),
         body, "podcasts", P, og_image=ld.get("image"), og_type="article", jsonld=ld, foot_sub=False)

# ---------- shows ----------
P = "../"
cards = "".join(f'<a class="card" href="{k}/" style="padding:18px;gap:6px"><h3>{esc(s["n"])}</h3><div class="meta">{esc(s["h"])}</div><p>{esc(s["d"])}</p><div class="n">{plural(sum(e["sh"] == k for e in EP), "episode")}</div></a>' for k, s in SH.items())
page("shows/", f"Shows we cover | {NAME}", f"The UFO and UAP podcasts {NAME} summarizes: {SHOW_LIST}.",
     f'<section class="pg"><h1>Shows we cover</h1><p>The shows we summarize so far. More will be added as the site grows.</p><div class="list">{cards}</div></section>', "podcasts", P)
P = "../../"
for k, s in SH.items():
    l = [e for e in EP if e["sh"] == k]
    page(f"shows/{k}/", f"{s['n']} podcast episode summaries | {NAME}", short(f"Plain-language summaries of {s['n']} episodes, hosted by {s['h']}. {s['d']}"),
         f'<section class="pg"><div class="crumb"><a href="{P}shows/">Shows</a></div><h1>{esc(s["n"])}</h1><p><span class="meta">Hosted by {esc(s["h"])}</span><br>{esc(s["d"])}</p><div class="meta">{plural(len(l), "episode")} summarized</div>{grid(l, P) if l else "<p class=empty>No episodes summarized yet.</p>"}</section>',
         "podcasts", P)

# ---------- topics ----------
P = "../"
# Topics with no episodes or news yet get no page (an empty page is thin content for search engines).
LIVE = [t for t in TP if topic_eps(t) or topic_news(t)]

# Weekly heat strip: news briefs plus podcast episodes per topic, by week (weeks start on Sunday).
HW = 8
def wk(d): x = datetime.date.fromisoformat(d); return x - datetime.timedelta(days=(x.weekday() + 1) % 7)
_last = wk(max([e["d"] for e in EP] + [n["d"] for n in NW]))
WEEKS = [_last - datetime.timedelta(weeks=i) for i in range(HW - 1, -1, -1)]
def heat(t):
    """{week start: [news, episodes]} for a topic."""
    h = {w: [0, 0] for w in WEEKS}
    for n in topic_news(t):
        if wk(n["d"]) in h: h[wk(n["d"])][0] += 1
    for e in topic_eps(t):
        if wk(e["d"]) in h: h[wk(e["d"])][1] += 1
    return h
HT = {t: heat(t) for t in LIVE}
def _recent(t): return [sum(HT[t][w][i] for w in WEEKS[-2:]) for i in (0, 1)]
HROWS = sorted((t for t in LIVE if any(sum(v) for v in HT[t].values())),
               key=lambda t: (-sum(_recent(t)), -sum(sum(v) for v in HT[t].values()), TP[t]["n"]))
def _lvl(n): return 0 if not n else 1 if n == 1 else 2 if n == 2 else 3 if n <= 4 else 4
def _wl(w): return f"{w:%b} {w.day}"
def _old(i): return ' class="old"' if i < HW - 3 else ""  # older weeks, hidden on phones
hhead = "".join(f'<th{_old(i)}>{_wl(w)}</th>' for i, w in enumerate(WEEKS))
hrows = ""
for t in HROWS:
    cells = ""
    for i, w in enumerate(WEEKS):
        nn, pp = HT[t][w]; tot = nn + pp
        tip = f'Week of {_wl(w)}: {plural(nn, "news brief")}, {plural(pp, "podcast episode")}'
        cells += f'<td class="hc h{_lvl(tot)}{" old" if _old(i) else ""}" title="{tip}" aria-label="{tip}">{tot or ""}</td>'
    rn, rp = _recent(t)
    recent = " · ".join(x for x in (f'{rn} news' if rn else "", plural(rp, "episode") if rp else "") if x) or "–"
    hrows += f'<tr><td><a href="{t}/">{esc(TP[t]["n"])}</a></td>{cells}<td class="hr">{recent}</td></tr>'
hkey = "".join(f'<span class="hc h{i}"></span>' for i in range(1, 5))
heatmap = (f'<p class="meta">Each square counts the news briefs and podcast episodes on a topic that week. Darker means more. '
           f'Hover over a square for the split; the last column shows the past two weeks.</p>'
           f'<div class="hkey">Fewer {hkey} More</div>'
           f'<div class="hm"><table><thead><tr><th>Topic</th>{hhead}<th class="hr">Past 2 weeks</th></tr></thead><tbody>{hrows}</tbody></table></div>')

page("topics/", f"Trending UFO and UAP topics in the news and on podcasts | {NAME}", "What UFO and UAP subjects are trending week by week across the news and podcasts, from Congress to Skinwalker Ranch, with every story and episode on each one.",
     f'<section class="pg"><h1>Trending</h1><p>What\'s coming up most in UFO and UAP news and on podcasts, week by week. Click a topic to see every news brief and episode on it, or follow a <a href="{P}stories/">running story</a> to see who has said what over time.</p>{heatmap}</section>',
     "topics", P)
P = "../../"
for t in LIVE:
    v = TP[t]; l = topic_eps(t); nl = topic_news(t); shs = list(dict.fromkeys(SH[e["sh"]]["n"] for e in l))
    bits = []
    if nl: bits.append(f'In {plural(len(nl), "news brief")}')
    if l: bits.append(f'discussed in {plural(len(l), "episode")} across {plural(len(shs), "show")}: {esc(", ".join(shs))}')
    meta = "; ".join(bits)
    meta = meta[:1].upper() + meta[1:]
    news_html = (f'<h2>In the news</h2><div class="nlist">{"".join(news_item(n, P) for n in nl)}</div>' if nl else "")
    eps_html = (f'<h2>On podcasts</h2>{grid(l, P)}' if l and nl else grid(l, P) if l else "")
    xs = [k for k in EX if t in EX[k].get("t", [])]
    if xs: meta += '<p class="xstart">Start here: ' + " · ".join(f'<a href="{P}explainers/{k}/">{esc(EX[k]["n"])}</a>' for k in xs) + "</p>"
    page(f"topics/{t}/", f"{v['n']}: UFO news and podcasts | {NAME}", short(f"{v['d']} News briefs and summaries of every podcast episode on it."),
         f'<section class="pg"><div class="crumb"><a href="{P}topics/">Trending</a></div><div class="kick">Topic</div><h1>{esc(v["n"])}</h1><p>{esc(v["d"])}</p><div class="meta">{meta}</div>{news_html}{eps_html}</section>',
         "topics", P)

# ---------- home (built after topics, for its trending section) ----------
# trending: the topics with the most news and episodes in the past two weeks (full table on /topics/)
_hot = [t for t in HROWS if sum(_recent(t))][:6]
trend_html = (f'<section class="more"><div class="colh"><h2>Trending</h2><a href="topics/">What\'s trending, week by week</a></div><div class="trl">'
              + "".join(f'<a class="tri" href="topics/{t}/"><b>{esc(TP[t]["n"])}</b><span class="meta">'
                        + " · ".join(x for x in (plural(_recent(t)[0], "news brief") if _recent(t)[0] else "", plural(_recent(t)[1], "episode") if _recent(t)[1] else "") if x)
                        + ' in the past 2 weeks</span></a>' for t in _hot) + '</div></section>') if _hot else ""

L = EP[0]; P = ""
def hl_news(n, P):
    pic = illo(n, P, "tn")
    txt = f'<div class="nk">{KD[n["k"]]} · {fd(n["d"])}</div><a href="{P}news/{n["id"]}/">{esc(n["h"])}</a>'
    if not pic: return f'<li>{txt}</li>'
    return f'<li class="hli"><a href="{P}news/{n["id"]}/" tabindex="-1" aria-hidden="true">{pic}</a><div>{txt}</div></li>'
def hl_ep(e, P):
    return f'<li><div class="nk" style="color:{SH[e["sh"]]["c"]}">{esc(SH[e["sh"]]["n"])} · {fd(e["d"])}</div><a href="{P}episodes/{e["s"]}/">{esc(e["h"])}</a></li>'
# stories that are both in the news and on the podcasts
XO = sorted((k for k in TH if news_on(k) and mentions(k)),
            key=lambda k: max([n["d"] for n in news_on(k)] + [e["d"] for e, _ in mentions(k)]), reverse=True)[:3]
def xo_card(k, P):
    ns = news_on(k)[:2]; eps = []
    for e, _ in mentions(k):
        if e not in eps: eps.append(e)
    nl = "".join(f'<li><a href="{P}news/{n["id"]}/">{esc(n["h"])}</a> <span class="meta">{fd(n["d"])}</span></li>' for n in ns)
    el = "".join(f'<li><span class="sd" style="background:{SH[e["sh"]]["c"]}"></span><a href="{P}episodes/{e["s"]}/">{esc(SH[e["sh"]]["n"])}</a> <span class="meta">{fd(e["d"])}</span></li>' for e in eps)
    return (f'<article class="xo"><h3>{esc(TH[k]["n"])}</h3><p>{esc(TH[k]["d"])}</p><div class="xog">'
            f'<div><div class="xl">In the news</div><ul>{nl}</ul></div><div><div class="xl">On the podcasts</div><ul>{el}</ul></div></div></article>')
TN = NW[0] if NW else None
news_col = (f'<div class="col"><div class="colh"><h2>The news</h2><a href="news/">All news</a></div>'
            f'<article class="ni nbig">' + (f'<a href="news/{TN["id"]}/" tabindex="-1" aria-hidden="true">{illo(TN, P, "nimg", eager=True)}</a>' if illo(TN, P) else "") + f'<div class="nk">{KD[TN["k"]]} · {fd(TN["d"])}</div><h3><a href="news/{TN["id"]}/">{esc(TN["h"])}</a></h3><p>{esc(TN["x"])}</p>'
            f'<div class="nsrc">Source: ' + " · ".join(f'<a href="{esc(x["u"])}" rel="noopener">{esc(x["n"])}</a>' for x in TN["src"]) + '</div></article>'
            f'<ul class="hl">{"".join(hl_news(n, P) for n in NW[1:5])}</ul></div>') if TN else ""
pod_col = (f'<div class="col"><div class="colh"><h2>The podcasts</h2><a href="podcasts/">All episodes</a></div>'
           f'<a href="episodes/{L["s"]}/" style="display:block;margin-bottom:12px">{cover(L, P)}</a>'
           f'<div class="nk" style="color:{SH[L["sh"]]["c"]}">{esc(SH[L["sh"]]["n"])} · {fd(L["d"])} · {ln(L["m"])}</div>'
           f'<h3 class="ph"><a href="episodes/{L["s"]}/">{esc(L["h"])}</a></h3><p>{esc(L["dk"])}</p>'
           f'<ul class="hl">{"".join(hl_ep(e, P) for e in EP[1:5])}</ul></div>')
xo_html = (f'<section class="xos"><div class="colh"><h2>Where the news meets the podcasts</h2></div>'
           f'<p class="meta" style="margin:0 0 12px">Stories that are making news and being discussed on the shows, side by side.</p>'
           f'<div class="xol">{"".join(xo_card(k, P) for k in XO)}</div></section>') if XO else ""
# newest or freshly updated first, so a quiet-day piece shows up on the home page
xhome = (f'<section class="more"><div class="colh"><h2>The big stories, explained</h2><a href="explainers/">All explainers</a></div><div class="list">'
         + "".join(f'<a class="card" href="explainers/{k}/" style="padding:18px;gap:6px"><h3>{esc(v["s"])}</h3><p>{esc(v["q"])}</p></a>' for k, v in sorted(EX.items(), key=lambda kv: kv[1]["u"], reverse=True)) + '</div></section>') if EX else ""
home = f"""<h1 class="vh">{NAME}: {TAGLINE}</h1>
<section class="split">{news_col}{signup(P, "top")}{pod_col}</section>
{xo_html}
{trend_html}
{xhome}
<section class="more"><div class="colh"><h2>More from the podcasts</h2><a href="podcasts/">Search all episodes</a></div>{grid(EP[5:11], P) if len(EP) > 5 else ""}</section>"""
home_js = """<script>
(()=>{const h=location.hash.slice(1);const m=h.match(/^(ep|show|topic)-([a-z0-9-]+)$/);
if(m){location.replace({ep:'episodes/',show:'shows/',topic:'topics/'}[m[1]]+m[2]+'/');return}
if(['shows','topics','guests','about'].includes(h)){location.replace(h+'/')}})();
</script>
"""
page("index.html", f"{NAME}: {TAGLINE}",
     f"UFO and UAP news and podcasts in plain language: the day's real developments with sources, and summaries of new episodes from {SHOW_LIST}.",
     home, "home", P, jsonld={"@context": "https://schema.org", "@type": "WebSite", "name": NAME, "url": SITE + "/"}, extra=home_js)

# ---------- people (and the old /guests/ addresses, which now forward to them) ----------
def redirect(path, to):
    os.makedirs(path, exist_ok=True)
    open(os.path.join(path, "index.html"), "w", encoding="utf-8").write(
        f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Moved | {NAME}</title>'
        f'<link rel="canonical" href="{esc(to)}"><meta http-equiv="refresh" content="0; url={esc(to)}">'
        f'</head><body><p>This page has moved to <a href="{esc(to)}">{esc(to)}</a>.</p></body></html>\n')
def p_meta(k):
    bits = []
    if guest_eps(k): bits.append(f'guest in {plural(len(guest_eps(k)), "episode")}')
    if PEP[k]: bits.append(f'talked about in {plural(len(PEP[k]), "episode")}')
    if PNW[k]: bits.append(f'in {plural(len(PNW[k]), "news brief")}')
    m = ", ".join(bits); return m[:1].upper() + m[1:]
P = "../"
pcards = "".join(f'<a class="card" href="{p_url(k, "../")}" style="padding:18px;gap:6px">'
                 + (f'<div class="kick">Explainer</div>' if GU[k].get("ex") else "")
                 + f'<div class="pch">{avatar(k, "../")}<h3>{esc(GU[k]["n"])}</h3></div><p>{esc(GU[k]["d"])}</p><div class="n">{p_meta(k)}</div></a>' for k in PLIVE)
page("people/", f"People in the UFO and UAP story | {NAME}",
     "Whistleblowers, lawmakers, researchers and witnesses in the UFO and UAP story, with every podcast episode and news brief that discusses them.",
     f'<section class="pg"><h1>People</h1><p>The people behind the UFO and UAP story: guests on the shows we cover, and the officials, witnesses and researchers they talk about. '
     f'Each page gathers what has been said about them, with every claim attributed to whoever made it. Most talked about first.</p><div class="list">{pcards}</div></section>',
     "people", P)
P = "../../"
def p_item(o, sents, P, is_news):
    if is_news:
        top = f'<div class="nk">{KD[o["k"]]} · {fd(o["d"])}</div><h3><a href="{P}news/{o["id"]}/">{esc(o["h"])}</a></h3>'
    else:
        top = (f'<div class="nk" style="color:{SH[o["sh"]]["c"]}">{esc(SH[o["sh"]]["n"])} · {fd(o["d"])}</div>'
               f'<h3><a href="{P}episodes/{o["s"]}/">{esc(o["h"])}</a></h3>')
    pts = [x for x in sents if x != o["h"]][:5]
    return f'<article class="pm">{top}' + (f'<ul>{"".join(f"<li>{esc(x)}</li>" for x in pts)}</ul>' if pts else "") + '</article>'
for k in PPAGE:
    v = GU[k]; l = guest_eps(k); pe = PEP[k]; pn = PNW[k]
    guest = f'<h2>Guest appearances</h2>{grid(l, P)}' if l else ""
    host = (f'<p class="xstart">Hosts <a href="{P}shows/{v["sh"]}/">{esc(SH[v["sh"]]["n"])}</a></p>') if v.get("sh") else ""
    news_html = (f'<h2>In the news</h2><p class="meta">What our news briefs say about {esc(v["n"])}, newest first.</p>'
                 + "".join(p_item(n, s, P, True) for n, s in pn)) if pn else ""
    pods = (f'<h2>Talked about on the podcasts</h2><p class="meta">What hosts and guests said about {esc(v["n"])}, newest first. These are their claims, not established facts.</p>'
            + "".join(p_item(e, s, P, False) for e, s in pe)) if pe else ""
    secs = guest + news_html + pods if l else news_html + pods
    ld = {"@context": "https://schema.org", "@type": "ProfilePage", "url": f"{SITE}/people/{k}/",
          "mainEntity": {"@type": "Person", "name": v["n"], "description": v["d"], **({"image": f"{SITE}/{PH[k]['f']}"} if k in PH else {})}}
    page(f"people/{k}/", f"{v.get('st') or v['n'] + ': UFO podcasts and news, summarized'} | {NAME}",
         short(f"{v['d']} Every podcast episode and news brief that discusses {v['n']}, summarized with sources."),
         f'<section class="pg"><div class="crumb"><a href="{P}people/">People</a></div><div class="kick">{"Guest" if l and not (pe or pn) else "Person"}</div>'
         f'<div class="phd">{avatar(k, P, "av avl")}<div><h1>{esc(v["n"])}</h1><p>{esc(v["d"])}</p><div class="meta">{p_meta(k)}</div>{host}</div></div>'
         + (credit(k) if k in PH else "") + f'{secs}</section>',
         "people", P, jsonld=ld)
redirect("guests", f"{SITE}/people/")
for k in GU:
    if guest_eps(k): redirect(f"guests/{k}", f"{SITE}/{p_url(k, '')}")
# someone whose page became an explainer keeps their old /people/<key>/ address, forwarding to it
for k in GU:
    if GU[k].get("ex"): redirect(f"people/{k}", f"{SITE}/explainers/{GU[k]['ex']}/")

# ---------- news page ----------
P = "../"
_days = []
for n in NW:
    if not _days or _days[-1][0] != n["d"]: _days.append((n["d"], []))
    _days[-1][1].append(n)
nbody = "".join(f'<h2 class="nday">{fd(d)}</h2><div class="nlist">{"".join(news_item(n, P) for n in items)}</div>' for d, items in _days)
page("news/", f"UFO and UAP news, made simple | {NAME}",
     "The day's real UFO and UAP news in plain language: Congress, government records, sightings and claims, each with a link to the original source.",
     f'<section class="pg"><h1>UAP news</h1><p>The real developments, in plain language, with a link to every source. Claims are reported as claims: who said it, and what has and hasn\'t been verified.</p>{nbody or "<p>No news yet.</p>"}</section>',
     "news", P)

# one page per brief, so search engines and AI assistants can find each story
P = "../../"
def news_ld(n):
    return {"@context": "https://schema.org", "@type": "NewsArticle", "headline": n["h"], "description": n["x"],
            "datePublished": n["d"], "dateModified": n["d"], "url": f"{SITE}/news/{n['id']}/",
            "mainEntityOfPage": f"{SITE}/news/{n['id']}/", "articleSection": KD[n["k"]],
            "author": {"@type": "Organization", "name": NAME, "url": SITE + "/"},
            "publisher": {"@type": "Organization", "name": NAME, "url": SITE + "/"},
            "isBasedOn": [x["u"] for x in n["src"]], "isAccessibleForFree": True}
for i, n in enumerate(NW):
    more = [m for m in NW if m is not n and set(m.get("th", [])) & set(n.get("th", []))][:4] or [m for m in NW if m is not n][:4]
    ml = "".join(f'<li><a href="{P}news/{m["id"]}/">{esc(m["h"])}</a> <span class="meta">{fd(m["d"])}</span></li>' for m in more)
    ths = "".join(f'<li>{story_link(t, P)}</li>' for t in n.get("th", []))
    body = (f'<section class="pg"><p class="meta"><a href="{P}news/">UAP news</a></p>{news_item(n, P, solo=True)}{share(f"{SITE}/news/{n['id']}/", n["h"])}{signup(P, "news")}'
            + (f'<h2>Part of these running stories</h2><ul>{ths}</ul>' if ths and not n.get("tk") else "")
            + (f'<h2>Background</h2><ul>' + "".join(f'<li><a href="{P}explainers/{k}/">{esc(EX[k]["n"])}</a></li>' for k in ex_for(n.get("t", []), n.get("th", []))[:3]) + '</ul>' if ex_for(n.get("t", []), n.get("th", [])) else "")
            + (f'<h2>People in this story</h2><ul>' + "".join(f'<li><a href="{p_url(k, P)}">{esc(GU[k]["n"])}</a> <span class="meta">· {esc(short(GU[k]["d"], 110))}</span></li>' for k in people_in(n)) + '</ul>' if people_in(n) else "")
            + (f'<h2>More news</h2><ul>{ml}</ul>' if ml else "") + '</section>')
    page(f"news/{n['id']}/", f"{n.get('st') or n['h']} | {NAME}", short(n["x"]), body, "news", P, og_image=card_url(f"news-{n['id']}"), og_type="article", jsonld=news_ld(n), foot_sub=False)

# ---------- explainers ----------
P = "../"
xcards = "".join(f'<a class="card" href="{k}/" style="padding:18px;gap:6px"><div class="kick">Explainer</div><h3>{esc(v["n"])}</h3><p>{esc(short(v["dk"], 220))}</p><div class="n">Updated {fd(v["u"])}</div></a>' for k, v in EX.items())
if EX:
    page("explainers/", f"UFO and UAP explainers: the big stories in plain language | {NAME}",
         "Plain-language guides to the biggest recurring UFO and UAP stories: the UAP Disclosure Act, AARO, David Grusch, crash retrieval claims and more, with sources.",
         f'<section class="pg"><h1>Explainers</h1><p>The big stories that keep coming back, explained from the start: what happened, who said what, what is verified and what is not, and where things stand now. Each one links to the latest news and podcast episodes on it, and we update them as things change.</p><div class="list">{xcards}</div></section>',
         "explainers", P)
P = "../../"
for k, v in EX.items():
    url = f"{SITE}/explainers/{k}/"
    secs = "".join(f'<h2>{esc(x["h"])}</h2><div class="body">{"".join(f"<p>{esc(p)}</p>" for p in x["p"])}</div>' for x in v["sec"])
    tl = ('<h2>Timeline</h2><ol class="tline xtl">' + "".join(f'<li><span class="td">{xd(x["d"])}</span><span>{esc(x["x"])}</span></li>' for x in v["tl"]) + "</ol>") if v.get("tl") else ""
    pods = ""
    for th in v.get("th", []):
        m = mentions(th)
        if not m: continue
        ol = "".join(f'<li><span class="sd" style="background:{SH[e["sh"]]["c"]}"></span><a href="{P}episodes/{e["s"]}/">{esc(SH[e["sh"]]["n"])}, {fd(e["d"])}</a> {ev_badge(c["ev"])}<br>{esc(c["x"])}</li>' for e, c in reversed(m))
        pods += f'<div class="cn"><div class="cnh"><b>{story_link(th, P)}</b></div><p>{esc(TH[th]["d"])}</p><ul>{ol}</ul></div>'
    pods = (f'<section class="conns"><h2>What the podcasts say</h2><p class="meta">What hosts and guests on the shows we cover have said about this story, newest first. These are their claims, labeled by how they are sourced.</p>{pods}</section>') if pods else ""
    nl = ex_news(k)[:8]
    news_html = f'<h2>Latest news</h2><div class="nlist">{"".join(news_item(n, P, eps=False) for n in nl)}</div>' if nl else ""
    faq = '<section class="faq"><h2>Common questions</h2>' + "".join(f'<h3>{esc(x["q"])}</h3><p>{esc(x["a"])}</p>' for x in v["faq"]) + "</section>"
    srcs = '<h2>Sources</h2><ul class="xsrc">' + "".join(f'<li><a href="{esc(x["u"])}" rel="noopener">{esc(x["n"])}</a></li>' for x in v["src"]) + "</ul>"
    eps = ex_eps(k)[:8]
    eplist = "".join(f'<li><a href="{P}episodes/{e["s"]}/">{esc(e["h"])}</a><div class="meta">{esc(SH[e["sh"]]["n"])} · {fd(e["d"])}</div></li>' for e in eps)
    tops = "".join(f'<li><a href="{P}topics/{t}/">{esc(TP[t]["n"])}</a></li>' for t in v.get("t", []) if t in LIVE)
    aside = (ex_box(v.get("ex", []), P, "Related explainers")
             + (f'<div class="box"><h3>Podcast episodes on this</h3><ul>{eplist}</ul></div>' if eplist else "")
             + (f'<div class="box"><h3>Topics</h3><ul>{tops}</ul></div>' if tops else ""))
    body = (f'<article class="ep xp"><div><div class="crumb"><a href="{P}explainers/">Explainers</a></div><div class="kick">Explainer</div><h1>{esc(v["n"])}</h1>'
            f'<div class="orig">Updated {fd(v["u"])} · {plural(len(v["src"]), "source")}</div>'
            f'<section class="kt"><h2>{esc(v["q"])}</h2><p>{esc(v["dk"])}</p></section>'
            f'{share(f"{SITE}/explainers/{k}/", v["n"])}{secs}{tl}{pods}{news_html}{faq}{srcs}'
            f'<p class="src">Written in our own words from the sources listed. Claims are attributed to the people who made them and are unverified unless an official record confirms them. {esc(NOTE)}</p>{signup(P, "ex")}</div>'
            f'<aside>{aside}</aside></article>')
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Article", "headline": v["n"], "description": short(v["dk"]), "url": url, "mainEntityOfPage": url,
         "dateModified": v["u"], "author": {"@type": "Organization", "name": NAME, "url": SITE + "/"},
         "publisher": {"@type": "Organization", "name": NAME, "url": SITE + "/"}, "citation": [x["u"] for x in v["src"]]},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": x["q"], "acceptedAnswer": {"@type": "Answer", "text": x["a"]}} for x in v["faq"]]}]}
    page(f"explainers/{k}/", f"{v.get('st') or v['n']} | {NAME}", short(v["dk"]), body, "explainers", P, og_image=card_url(f"ex-{k}"), og_type="article", jsonld=ld, foot_sub=False)

# ---------- search: one page, and search/index.json that assets/search.js reads in the browser ----------
# Each entry: k kind, h title, u url (from the site root), d date, s snippet shown in results, x more text to match.
def _j(*parts): return " ".join(p for p in parts if p)
def _sn(xs): return " ".join(x if x.rstrip()[-1:] in ".!?\"'" else x.rstrip() + "." for x in xs if x)  # list items as sentences
def _tn(ks, D): return " ".join(D[k]["n"] for k in ks if k in D)
SX = []
for n in NW:
    SX.append(dict(k="news", h=n["h"], u=f"news/{n['id']}/", d=n["d"], s=n["x"],
                   x=_j(_sn(n.get("tk", [])), n["q"][0] if n.get("q") else "", " ".join(x["n"] for x in n["src"]),
                        _tn(n.get("t", []), TP), _tn(n.get("th", []), TH), KD.get(n["k"], ""))))
for e in EP:
    SX.append(dict(k="episode", h=e["h"], u=f"episodes/{e['s']}/", d=e["d"], s=e["dk"], m=f"{SH[e['sh']]['n']} · {e['g']}",
                   x=_j(_sn(e.get("tk", [])), _sn(e.get("p", [])), _sn(c["x"] for c in e.get("cl", [])),
                        e["g"], SH[e["sh"]]["n"], SH[e["sh"]]["h"], _tn(e.get("t", []), TP), _tn(e.get("gs", []), GU), e.get("o", ""))))
for k, v in EX.items():
    SX.append(dict(k="explainer", h=v["n"], u=f"explainers/{k}/", d=v["u"], s=v["dk"],
                   x=_j(v["q"], " ".join(x["h"] + " " + " ".join(x["p"]) for x in v["sec"]), _sn(x["x"] for x in v.get("tl", [])),
                        " ".join(x["q"] + " " + x["a"] for x in v["faq"]), _tn(v.get("t", []), TP), _tn(v.get("th", []), TH))))
for k in STORIES:
    SX.append(dict(k="story", h=TH[k]["n"], u=f"stories/{k}/", d=th_news_last(k), s=TH[k]["d"],
                   x=" ".join(c["x"] + " " + (c.get("who") or e["g"]) for e, c in mentions(k))))
for t in LIVE: SX.append(dict(k="topic", h=TP[t]["n"], u=f"topics/{t}/", s=TP[t]["d"]))
for k in PPAGE: SX.append(dict(k="person", h=GU[k]["n"], u=f"people/{k}/", s=GU[k]["d"], x=" ".join(GU[k].get("m", []))))
for k, v in SH.items(): SX.append(dict(k="show", h=v["n"], u=f"shows/{k}/", s=v["d"], x=v["h"]))
os.makedirs("search", exist_ok=True)
for r in SX:  # long summaries are cut for display, but their full text stays searchable
    if len(r["s"]) > 240: r["x"], r["s"] = _j(r["s"], r.get("x", "")), short(r["s"], 240)
json.dump([{a: b for a, b in r.items() if b} for r in SX], open("search/index.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
JSV = hashlib.sha1(open("assets/search.js", "rb").read()).hexdigest()[:8]
P = "../"
_chips = "".join(f'<button type="button" data-k="{k}" aria-pressed="{"true" if k == "" else "false"}">{n}</button>'
                 for k, n in [("", "All"), ("news", "News"), ("episode", "Episodes"), ("explainer", "Explainers"), ("story", "Stories"), ("more", "Topics, people and shows")])
page("search/", f"Search | {NAME}", f"Search every {NAME} news brief, podcast episode summary, explainer and running story.",
     f'<section class="pg sx"><h1>Search</h1>'
     f'<form class="sxf" role="search" action="./" method="get"><label class="vh" for="sx-q">Search {NAME}</label>'
     f'<input id="sx-q" type="search" name="q" placeholder="Try Grusch, Skinwalker, Burlison, orbs" autocomplete="off" autofocus>'
     f'<button type="submit">Search</button></form>'
     f'<div class="sxk" role="group" aria-label="Show only">{_chips}</div>'
     f'<p class="meta" id="sx-n" aria-live="polite">Search {len(NW)} news briefs, {len(EP)} episode summaries, {len(EX)} explainers and {len(STORIES)} running stories.</p>'
     f'<ol class="sxr" id="sx-r"></ol>'
     f'<noscript><p>Search needs JavaScript. You can browse <a href="{P}news/">the news</a>, <a href="{P}podcasts/">podcast episodes</a> and <a href="{P}explainers/">explainers</a> instead.</p></noscript></section>',
     "search", P, extra=f'<script src="{P}assets/search.js?v={JSV}" defer></script>\n')

# ---------- about, 404 ----------
P = "../"
# ---------- stories: one page per running thread, every podcast mention and news brief on it ----------
SHOWN = {"claim": ("unsourced claim", "unsourced claims"), "secondhand": ("secondhand account", "secondhand accounts"),
         "firsthand": ("firsthand account", "firsthand accounts"), "documents": ("claim citing documents", "claims citing documents"),
         "official": ("official record", "official records"), "disputed": ("disputed claim", "disputed claims")}
P = "../"
if STORIES:
    scards = "".join(th_card(k, P) for k in STORIES)
    page("stories/", f"Running UFO and UAP stories: who has said what | {NAME}",
         "The UFO and UAP stories that keep coming back on podcasts and in the news, each with a dated record of who said what and how well it is sourced.",
         f'<section class="pg"><h1>Running stories</h1><p>The stories that keep coming back across the shows we cover and in the news. Each page keeps a dated record of who said what, labeled by how it is sourced, so you can see how a claim has grown, changed or held up.</p><div class="feed">{scards}</div></section>',
         "topics", P)
P = "../../"
for k in STORIES:
    v, m, nl, shs = TH[k], mentions(k), news_on(k), th_shows(k)
    best, disp = status(k)
    url = f"{SITE}/stories/{k}/"
    rows = [(e["d"], 1, f'<li class="tl-p"><div class="tld">{fd(e["d"])} · <span class="sd" style="background:{SH[e["sh"]]["c"]}"></span><a href="{P}episodes/{e["s"]}/">{esc(SH[e["sh"]]["n"])}</a></div>'
             f'<div class="cnh"><b>{esc(c.get("who") or e["g"])}</b>{ev_badge(c["ev"])}</div><p>{esc(c["x"])}</p></li>') for e, c in m]
    rows += [(n["d"], 0, f'<li class="tl-n"><div class="tld">{fd(n["d"])} · In the news · {esc(", ".join(dict.fromkeys(x["n"] for x in n["src"])))}</div>'
              f'<p><a href="{P}news/{n["id"]}/">{esc(n["h"])}</a></p></li>') for n in nl]
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    counts = {}
    for _, c in m: counts[c["ev"]] = counts.get(c["ev"], 0) + 1
    mix = "; ".join(f'{n} {SHOWN[ev][n != 1]}' for ev, n in sorted(counts.items(), key=lambda x: -x[1]) if ev in SHOWN)
    who = list(dict.fromkeys(c.get("who") or e["g"] for e, c in m))
    summary = []
    if m: summary.append(f'Discussed {plural(len(m), "time")} on {plural(len(shs), "show")} ({esc(", ".join(shs))}).')
    if nl: summary.append(f'In {plural(len(nl), "news brief")}.')
    summary.append(f'Last update {fd(th_news_last(k))}.')
    faq = []
    if m:
        faq.append((f'Which UFO podcasts have discussed {"t" + v["n"][1:] if v["n"].startswith("The ") else v["n"]}?',
                    "; ".join(f'{SH[e["sh"]]["n"]} on {fd(e["d"])} ({c.get("who") or e["g"]})' for e, c in reversed(m)) + "."))
        faq.append(("Has any of this been verified?",
                    (f'Of {plural(len(m), "podcast mention")}, the best-sourced is labeled "{EV[best]}" by {NAME}. ' if best in EV else "")
                    + ("At least one account is disputed. " if disp else "")
                    + "Claims made on podcasts are the speakers' own and are unverified unless an official record confirms them."))
    faqh = '<section class="faq"><h2>Common questions</h2>' + "".join(f'<h3>{esc(q)}</h3><p>{esc(a)}</p>' for q, a in faq) + "</section>" if faq else ""
    exs = ex_for((), [k])
    aside = (ex_box(exs[:3], P, "Background") if exs else "") + (
        '<div class="box"><h3>More running stories</h3><ul>' + "".join([f'<li>{story_link(o, P)}</li>' for o in STORIES if o != k][:6]) + "</ul></div>")
    body = (f'<article class="ep xp"><div><div class="crumb"><a href="{P}stories/">Running stories</a></div><div class="kick">Running story</div>'
            f'<h1>{esc(v["n"])}: who has said what</h1><p class="dek">{esc(v["d"])}</p>'
            f'<div class="orig">{" ".join(summary)}</div><div>{ev_badge(best) if m else ""}{ev_badge("disputed") if disp else ""}</div>'
            f'{share(url, v["n"] + ": who has said what")}'
            f'<h2>Timeline</h2><p class="meta">Newest first. Podcast claims are labeled by how they are sourced'
            + (f' ({esc(mix)})' if mix else "") + f'. They are the speakers\' own and unverified unless an official record confirms them.</p>'
            f'<ul class="tl">{"".join(r[2] for r in rows)}</ul>{faqh}'
            f'<p class="src">Built from our episode summaries, which are written from the full transcripts, and from our news briefs. {esc(NOTE)}</p></div>'
            f'<aside>{aside}</aside></article>')
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Article", "headline": f'{v["n"]}: who has said what', "description": v["d"], "url": url, "mainEntityOfPage": url,
         "dateModified": th_news_last(k), "author": {"@type": "Organization", "name": NAME, "url": SITE + "/"},
         "publisher": {"@type": "Organization", "name": NAME, "url": SITE + "/"}}]
        + ([{"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}] if faq else [])}
    page(f"stories/{k}/", f'{v["n"]}: what UFO podcasts and the news have said | {NAME}',
         short(f'{v["d"]} {" ".join(summary)}'), body, "topics", P, og_image=card_url(f"story-{k}"), og_type="article", jsonld=ld)

page("about/", f"About | {NAME}", f"Why {NAME} exists and how its UFO and UAP news briefs and podcast summaries are written.",
     f'<section class="pg"><h1>About</h1><p>The UFO and UAP story moves in two places at once: in the news (Congress, government records, official reports) and on long-form podcasts where whistleblowers, journalists and researchers talk for hours. {NAME} follows both and makes them simple.</p>'
     f'<p><b>News:</b> every day we pick out the real developments and explain them in a few sentences, with a link to every source. <b>Podcasts:</b> we summarize new episodes in plain language so you can see what was said and decide what is worth a full listen. When a story shows up in both, we link them.</p>'
     f'<p>We report claims as claims: who made them, where, and what has and hasn\'t been verified. We don\'t vouch for them.</p>'
     f'<p class="meta">{len(NW)} news stories and {len(EP)} episodes from {len(SH)} shows so far. Daily and weekly emails are coming soon.</p></section>',
     "about", P)
# 404 is served at any depth, so it uses absolute links.
P404 = SITE + "/"
page("404.html", f"Page not found | {NAME}", "That page doesn't exist.",
     f'<section class="pg"><h1>Page not found</h1><p>That page doesn\'t exist. <a href="{P404}">Go to the homepage</a>.</p></section>', "", P404)

# ---------- sitemap ----------
latest = EP[0]["d"]
urls = [("", latest), ("podcasts/", latest), ("shows/", latest), ("topics/", latest), ("people/", latest), ("about/", latest)]
urls += [(f"episodes/{e['s']}/", e["d"]) for e in EP]
urls += [(f"shows/{k}/", max([e["d"] for e in EP if e["sh"] == k], default=latest)) for k in SH]
urls += [(f"topics/{t}/", max([e["d"] for e in topic_eps(t)] + [n["d"] for n in topic_news(t)])) for t in LIVE]
urls += [("news/", NW[0]["d"])] if NW else []
urls += [(f"news/{n['id']}/", n["d"]) for n in NW]
urls += [(f"people/{k}/", max([e["d"] for e in guest_eps(k)] + [e["d"] for e, _ in PEP[k]] + [n["d"] for n, _ in PNW[k]])) for k in PPAGE]
urls += [("explainers/", max(v["u"] for v in EX.values()))] if EX else []
urls += [(f"explainers/{k}/", v["u"]) for k, v in EX.items()]
urls += [("stories/", th_news_last(STORIES[0]))] if STORIES else []
urls += [(f"stories/{k}/", th_news_last(k)) for k in STORIES]
sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
sm += "".join(f"  <url><loc>{esc(SITE + '/' + u)}</loc><lastmod>{d}</lastmod></url>\n" for u, d in urls)
sm += "</urlset>\n"
open("sitemap.xml", "w", encoding="utf-8").write(sm)

# ---------- feed, robots, llms.txt, CNAME ----------
def rfc822(d): return datetime.datetime.combine(datetime.date.fromisoformat(d), datetime.time(12)).strftime("%a, %d %b %Y %H:%M:%S +0000")
items = [(n["d"], n["h"], f"{SITE}/news/{n['id']}/", n["x"]) for n in NW]
items += [(e["d"], f"{e['h']} ({SH[e['sh']]['n']})", f"{SITE}/episodes/{e['s']}/", e["dk"]) for e in EP]
items.sort(key=lambda x: x[0], reverse=True)
rss = ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>\n'
       f'<title>{NAME}</title><link>{SITE}/</link><description>{esc(TAGLINE)}</description><language>en-us</language>\n'
       f'<atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>\n'
       + "".join(f'<item><title>{esc(h)}</title><link>{u}</link><guid>{u}</guid><pubDate>{rfc822(d)}</pubDate><description>{esc(x)}</description></item>\n'
                 for d, h, u, x in items[:40]) + "</channel></rss>\n")
open("feed.xml", "w", encoding="utf-8").write(rss)
open("robots.txt", "w", encoding="utf-8").write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
llms = [f"# {NAME}", "", f"> {TAGLINE}. Daily plain-language briefs on real UFO and UAP developments (Congress, government records, "
        f"credible sightings, on-the-record claims) and summaries of long-form UAP podcast episodes from {SHOW_LIST}.", "",
        "Editorial rules: briefs and summaries are written in our own words; claims are attributed to whoever made them and labeled "
        "as unverified unless an official record confirms them; every brief links to its sources; no full transcripts are published.", "",
        "## Sections", f"- [UAP news]({SITE}/news/): every brief, newest first", f"- [Podcast episodes]({SITE}/podcasts/): every summarized episode",
        f"- [Explainers]({SITE}/explainers/): plain-language guides to the big recurring stories", f"- [Running stories]({SITE}/stories/): who has said what on each recurring story", f"- [Topics]({SITE}/topics/)", f"- [About]({SITE}/about/)", f"- [RSS feed]({SITE}/feed.xml)", "", "## Latest news"]
llms += [f"- [{n['h']}]({SITE}/news/{n['id']}/) ({n['d']}): {short(n['x'], 200)}" for n in NW[:30]]
llms += ["", "## Explainers"]
llms += [f"- [{v['n']}]({SITE}/explainers/{k}/) (updated {v['u']}): {short(v['dk'], 240)}" for k, v in EX.items()]
llms += ["", "## Running stories (who has said what, with sourcing labels)"]
llms += [f"- [{TH[k]['n']}]({SITE}/stories/{k}/) (updated {th_news_last(k)}): {TH[k]['d']}" for k in STORIES]
llms += ["", "## Latest podcast episodes"]
llms += [f"- [{e['h']}]({SITE}/episodes/{e['s']}/) ({SH[e['sh']]['n']}, {e['d']}): {e['dk']}" for e in EP[:30]]
open("llms.txt", "w", encoding="utf-8").write("\n".join(llms) + "\n")
if CFG.get("domain"): open("CNAME", "w", encoding="utf-8").write(CFG["domain"] + "\n")
elif os.path.exists("CNAME"): os.remove("CNAME")

print(f"Built {len(EP)} episode pages, {len(SH)} show pages, {len(LIVE)} topic pages, {len(PPAGE)} people pages, {len(NW)} news pages, {len(EX)} explainer pages, {len(STORIES)} story pages, sitemap with {len(urls)} URLs.")
