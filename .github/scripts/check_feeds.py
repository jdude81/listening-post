"""Free feed check for UAPdate breaking news.

Reads the four watched RSS feeds and lists UAP candidates from the last 3 days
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
    ("Liberation Times", "https://www.liberationtimes.com/home?format=rss"),
    ("The Debrief", "https://thedebrief.org/rss/THEDEBRIEF/full"),
    ("The Black Vault", "https://www.theblackvault.com/documentarchive/feed/"),
    ("NewsNation", "https://www.newsnationnow.com/space/ufo/feed/"),
]
UAP = re.compile(r"\b(ufos?|uaps?|unidentified (anomalous|aerial|flying)|aaro|flying saucers?|"
                 r"project blue book|disclosure act|non-human)\b", re.I)
MAX_AGE = 3 * 86400


def norm(u):
    return u.split("?")[0].split("#")[0].rstrip("/")


def is_candidate(outlet, link, title, cats):
    if outlet == "Liberation Times":
        return True
    if outlet == "NewsNation":
        return "/podcasts-newsnation/" not in link
    if outlet == "The Debrief" and "/THEDEBRIEF/uap/" in link:
        return True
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
            title = (it.findtext("title") or "").strip()
            cats = [c.text or "" for c in it.findall("category")]
            try:
                age = now - email.utils.parsedate_to_datetime(it.findtext("pubDate")).timestamp()
            except Exception:
                age = 0
            if not link or age > MAX_AGE or link in known or link in seen:
                continue
            if is_candidate(outlet, link, title, cats):
                new.append(f"{outlet}: {title} {link}")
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
