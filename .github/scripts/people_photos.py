"""Find a freely licensed photo for each person in data/guests.json and save it for their People page.

Runs in GitHub Actions (.github/workflows/people-photos.yml), because Wikimedia rate-limits shared cloud IPs.

How a photo is chosen, so a page never shows the wrong face or an image we may not reuse:
- Only the image Wikidata lists as the person's own picture (property P18). These live on Wikimedia Commons,
  which only accepts free licenses, and the license is checked again here.
- The person is found through their English Wikipedia article. A guests.json entry can pin it with
  "wp": "Article title", a Commons file with "img": "File name.jpg", or a Wikidata item with "wd": "Q123", or turn photos off with "wp": "" (someone with no
  article, or whose identity is disputed).
  Without a pin, the article must have exactly the person's name, its Wikidata item must be a human, and its
  opening must mention UFOs or UAP, so a namesake (a different Chris Roberts) is never picked up.
- Nothing is generated or edited beyond cropping to a square and resizing.

Writes assets/people/<key>.jpg and data/photos.json ({key: {f, by, lic, licu, src, wp}}). People already in
photos.json are left alone; delete an entry (and its jpg) to look again.
"""
import io, json, os, re, sys, time, urllib.parse, urllib.request
from html import unescape

from PIL import Image

UA = {"User-Agent": "UAPdateBot/1.0 (https://uapdate.com; static site build) python-urllib"}
FREE = re.compile(r"^(public domain|pd|cc0|cc[ -]by(-sa)?( \d\.\d)?|cc[ -]by(-sa)? \d\.\d [a-z]+)", re.I)
TOPIC = re.compile(r"\b(UFOs?|UAPs?|unidentified (anomalous|aerial|flying)|ufolog\w*|extraterrestrial|alien abduction)", re.I)
TITLES = re.compile(r"^(?:Rep|Sen|Dr|Gen|Adm|Col|Lt|Cmdr|Maj|Capt|Prof)\.\s+")
SIZE = 320


def get(url, raw=False):
    for i in range(5):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
            return data if raw else json.loads(data)
        except Exception as e:  # 429s are common: back off and retry
            print(f"  retry {i + 1}: {e}", file=sys.stderr)
            time.sleep(10 * (i + 1))
    raise RuntimeError(f"gave up on {url}")


def wp(**q): return get("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(dict(format="json", formatversion=2, **q)))
def text(s): return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


def find(key, person):
    if person.get("img"): return image(person["img"], person["n"])  # a pinned Commons file, e.g. an official portrait
    if person.get("wd"): return pick(person["wd"], person["n"])
    pinned = "wp" in person
    title = person["wp"] if pinned else TITLES.sub("", person["n"])
    if not title: return None, "photos turned off in guests.json"
    r = wp(action="query", titles=title, redirects=1, prop="pageprops|extracts", exintro=1, explaintext=1, ppprop="wikibase_item|disambiguation")
    page = r["query"]["pages"][0]
    if page.get("missing"): return None, f"no Wikipedia article called {title!r}"
    if "disambiguation" in page.get("pageprops", {}): return None, f"{title!r} is a disambiguation page"
    if not pinned and not TOPIC.search(page.get("extract", "")[:3000]): return None, f"article {page['title']!r} doesn't mention UFOs or UAP"
    qid = page.get("pageprops", {}).get("wikibase_item")
    if not qid: return None, "article has no Wikidata item"
    return pick(qid, page["title"])


def pick(qid, label):
    claims = get(f"https://www.wikidata.org/w/api.php?action=wbgetclaims&format=json&entity={qid}")["claims"]
    if not any(c["mainsnak"].get("datavalue", {}).get("value", {}).get("id") == "Q5" for c in claims.get("P31", [])):
        return None, f"{qid} is not a person"
    imgs = [c["mainsnak"]["datavalue"]["value"] for c in claims.get("P18", []) if "datavalue" in c["mainsnak"]]
    if not imgs: return None, "Wikidata has no picture for them"
    return image(imgs[0], label)


def image(file, label):
    info = wp(action="query", titles="File:" + file, prop="imageinfo", iiprop="url|extmetadata", iiurlwidth=480)["query"]["pages"][0]["imageinfo"][0]
    m = info["extmetadata"]
    lic = text(m.get("LicenseShortName", {}).get("value"))
    if not FREE.match(lic): return None, f"license {lic!r} is not one we reuse"
    by = text(m.get("Artist", {}).get("value")) or text(m.get("Credit", {}).get("value")) or "Unknown"
    return dict(img=info["thumburl"], by=by[:90], lic=lic, licu=m.get("LicenseUrl", {}).get("value", ""),
                src=info["descriptionurl"], wp=label), None


def square(data):
    im = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = im.size; s = min(w, h)
    top = 0 if h <= w else min(int(h * 0.08), h - s)  # portraits: keep the head, trim from the bottom
    return im.crop(((w - s) // 2, top, (w - s) // 2 + s, top + s)).resize((SIZE, SIZE), Image.LANCZOS)


def main():
    people = json.load(open("data/guests.json", encoding="utf-8"))
    photos = json.load(open("data/photos.json", encoding="utf-8")) if os.path.exists("data/photos.json") else {}
    os.makedirs("assets/people", exist_ok=True)
    for key, person in people.items():
        if key in photos: continue
        try: found, why = find(key, person)
        except Exception as e: found, why = None, f"lookup failed: {e}"
        if not found:
            print(f"{key}: no photo ({why})"); continue
        square(get(found.pop("img"), raw=True)).save(f"assets/people/{key}.jpg", quality=84)
        photos[key] = {"f": f"assets/people/{key}.jpg", **found}
        print(f"{key}: {found['wp']} · {found['lic']} · {found['by']}")
        time.sleep(1)
    json.dump(dict(sorted(photos.items())), open("data/photos.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
