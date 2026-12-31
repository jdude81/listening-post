"""Free feed check for UAPdate breaking news.

Reads the watched RSS feeds and lists UAP candidates from the last 3 days
whose link is not yet a source in data/news.json and was not already handed to
Claude. Only when there is something new does the workflow start the
"UAPdate breaking news" Claude task, so quiet hours cost no Claude usage.

Usage: check_feeds.py <seen.json> <out.txt>
Writes the new links (one per line, with outlet and title) to out.txt and
adds them to seen.json. If seen.json does not exist yet, it is seeded with
everything currently in the feeds and nothing is reported.
"""
import email.utils
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

FEEDS = [
    # The original four specialist outlets.
    ("Liberation Times", "https://www.liberationtimes.com/home?format=rss"),
    ("The Debrief", "https://thedebrief.org/rss/THEDEBRIEF/full"),
    ("The Black Vault", "https://www.theblackvault.com/documentarchive/feed/"),
    ("NewsNation", "https://www.newsnationnow.com/space/ufo/feed/"),
    # Added Dec 31, 2026 (James asked for more sources after a quiet week).
    ("Ask a Pol", "https://www.askapoluaps.com/feed"),
    ("New Space Economy", "https://newspaceeconomy.ca/feed/"),
    ("DefenseScoop", "https://defensescoop.com/feed/"),
    ("War Department releases", "https://www.war.gov/DesktopModules/ArticleCS/RSS.ashx?ContentType=9&Site=945&max=10"),
    ("War Department news", "https://www.war.gov/DesktopModules/ArticleCS/RSS.ashx?ContentType=1&Site=945&max=10"),
    ("Rep. Burlison", "https://burlison.house.gov/rss.xml"),
    ("Congress bills (govinfo)", "https://www.govinfo.gov/rss/bills.xml"),
    # Mainstream catch-all: Google News search, kept only for the outlets in MAINSTREAM.
    ("Google News", "https://news.google.com/rss/search?q=UAP+OR+UFO+OR+UFOs+OR+%22unidentified+anomalous%22"
                    "+OR+AARO+when:3d&hl=en-US&gl=US&ceid=US:en"),
]

# Outlets whose Google News results count. Tabloids, aggregators, local TV,
# games and entertainment sites are left out on purpose.
MAINSTREAM = {
    "washingtonpost.com", "nytimes.com", "wsj.com", "apnews.com", "reuters.com", "bloomberg.com",
    "politico.com", "thehill.com", "rollcall.com", "axios.com", "punchbowl.news", "npr.org",
    "cnn.com", "foxnews.com", "nbcnews.com", "cbsnews.com", "abcnews.go.com", "usatoday.com",
    "newsweek.com", "time.com", "theatlantic.com", "washingtonexaminer.com",
    "military.com", "stripes.com", "defensescoop.com", "breakingdefense.com", "defenseone.com",
    "defensenews.com", "twz.com", "airandspaceforces.com", "federalnewsnetwork.com",
    "scientificamerican.com", "space.com", "newscientist.com", "nature.com", "science.org",
    "leonarddavid.com", "earthsky.org",
    "bbc.com", "bbc.co.uk", "theguardian.com", "thetimes.com", "telegraph.co.uk", "independent.co.uk",
    "ctvnews.ca", "cbc.ca", "abc.net.au", "aljazeera.com", "france24.com", "japantimes.co.jp",
    "koreaherald.com", "koreatimes.co.kr", "en.yna.co.kr", "scmp.com",
}
UAP = re.compile(r"\b(ufos?|uaps?|unidentified (anomalous|aerial|flying)|aaro|flying saucers?|"
                 r"project blue book|uapda|uap disclosure act|non-human)\b", re.I)
MAX_AGE = 3 * 86400


def norm(u):
    return u.split("?")[0].split("#")[0].rstrip("/")


def site_of(url):
    host = url.split("/")[2].lower() if "//" in url else ""
    return host[4:] if host.startswith("www.") else host


def mainstream(site):
    return (site in MAINSTREAM or site.endswith(".gov") or site.endswith(".mil")
            or any(site.endswith("." + m) for m in MAINSTREAM))


def is_candidate(outlet, link, title, cats):
    if outlet in ("Liberation Times", "Ask a Pol"):
        return True
    if outlet == "NewsNation":
        return "/podcasts-newsnation/" not in link
    if outlet == "The Debrief" and "/THEDEBRIEF/uap/" in link:
        return True
    if outlet == "New Space Economy":
        # Many daily background essays: only its news items and daily UFO/UAP roundup.
        if not ("Current News" in cats or title.upper().startswith("UFO/UAP NEWS")):
            return False
    return bool(UAP.search(title) or any(UAP.search(c) for c in cats))


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def main(seen_path, out_path):
    known = set()
    for item in json.load(open("data/news.json")):
        for s in item.get("src", []):
            known.add(norm(s["u"]))
    try:
        seen = set(json.load(open(seen_path)))
        first_run = False
    except FileNotFoundError:
        seen, first_run = set(), True

    now, new, failed = time.time(), [], []
    for outlet, url in FEEDS:
        try:
            root = ET.fromstring(fetch(url))
        except Exception as e:  # one bad feed must not stop the others
            failed.append(f"{outlet}: {e}")
            continue
        for it in root.iter("item"):
            link = norm(it.findtext("link") or "")
            title = " ".join((it.findtext("title") or "").replace("\xa0", " ").split())
            via = outlet
            if outlet == "Google News":
                # Links are Google redirects; the outlet is in <source url=...>.
                src = it.find("source")
                site = site_of(src.get("url", "")) if src is not None else ""
                if not mainstream(site) or not UAP.search(title):
                    continue
                via = f"{src.text or site} ({site}, via Google News; search the headline for the real link)"
            cats = [c.text or "" for c in it.findall("category")]
            try:
                age = now - email.utils.parsedate_to_datetime(it.findtext("pubDate")).timestamp()
            except Exception:
                age = 0
            if not link or age > MAX_AGE or link in known or link in seen:
                continue
            if is_candidate(outlet, link, title, cats):
                new.append(f"{via}: {title} {link}")
                seen.add(link)

    for f in failed:
        print("Feed failed:", f)
    json.dump(sorted(seen), open(seen_path, "w"), indent=0)
    if first_run:
        print(f"First run: remembered {len(new)} current items, starting nothing.")
        new = []
    open(out_path, "w").write("\n".join(new))
    print(f"{len(new)} new candidate(s)")
    for n in new:
        print(" ", n)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
