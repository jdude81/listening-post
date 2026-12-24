#!/usr/bin/env python3
"""Find each news brief's picture: the preview image (og:image) of the outlet article it links to.

    python3 .github/scripts/news_images.py      # fills data/news_images.json

Runs in GitHub Actions (.github/workflows/news-images.yml), which can reach every outlet. The site
shows the outlet's image straight from the outlet's own server, credited and linked to the article,
and falls back to our drawn picture (artwork.py) when there is none or it fails to load. We never copy
the image into this repository.

data/news_images.json: {"<news id>": {"u": image URL or "", "by": outlet name, "src": article URL,
"tried": "YYYY-MM-DD", "n": attempts}}. A brief with no image is tried again after 2 days, at most 3 times.
"""
import datetime, html, json, os, re, sys, urllib.request
from urllib.parse import urljoin

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NEWS = os.path.join(ROOT, "data", "news.json")
OUT = os.path.join(ROOT, "data", "news_images.json")
UA = "Mozilla/5.0 (compatible; UAPdate preview fetcher; +https://uapdate.com/about/)"
META = re.compile(r"<meta\b[^>]*>", re.I)
ATTR = re.compile(r'(\w[\w:-]*)\s*=\s*("([^"]*)"|\'([^\']*)\')')


def og_image(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=15) as r:
        page = r.read(600_000).decode("utf-8", "replace")
        final = r.geturl()
    found = {}
    for tag in META.findall(page):
        a = {m.group(1).lower(): m.group(3) if m.group(3) is not None else m.group(4) for m in ATTR.finditer(tag)}
        key = (a.get("property") or a.get("name") or "").lower()
        if key in ("og:image", "og:image:secure_url", "og:image:url", "twitter:image", "twitter:image:src") and a.get("content"):
            found.setdefault(key, html.unescape(a["content"].strip()))
    for key in ("og:image:secure_url", "og:image", "og:image:url", "twitter:image", "twitter:image:src"):
        if key in found:
            u = urljoin(final, found[key])
            if u.startswith("http://"): u = "https://" + u[7:]
            if u.startswith("https://") and not any(c in u for c in '"<> '):
                return u
    return ""


def main():
    news = json.load(open(NEWS, encoding="utf-8"))
    cache = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    today = datetime.date.today()
    changed = False
    for n in news:
        c = cache.get(n["id"])
        if c and (c["u"] or c["n"] >= 3 or (today - datetime.date.fromisoformat(c["tried"])).days < 2):
            continue
        hit = {"u": "", "by": "", "src": ""}
        for s in n["src"]:
            try:
                u = og_image(s["u"])
            except Exception as e:  # blocked, timed out, gone: try the next source
                print(f"{n['id']}: {s['n']}: {e}", file=sys.stderr)
                continue
            if u:
                hit = {"u": u, "by": s["n"], "src": s["u"]}
                break
        cache[n["id"]] = {**hit, "tried": today.isoformat(), "n": (c["n"] if c else 0) + 1}
        print(f"{n['id']}: {hit['u'] or 'no image'}")
        changed = True
    for k in [k for k in cache if k not in {n["id"] for n in news}]:
        del cache[k]; changed = True
    if changed:
        json.dump(cache, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        open(OUT, "a").write("\n")


if __name__ == "__main__":
    main()
