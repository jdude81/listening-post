#!/usr/bin/env python3
"""Make an AI illustration for each news brief that doesn't have one yet (Gemini "Nano Banana").

    GEMINI_API_KEY=... python3 .github/scripts/news_illustrations.py

Runs in GitHub Actions (.github/workflows/news-images.yml) with the repository secret GEMINI_API_KEY.
Each picture is made once and saved as assets/illos/news-<id>.jpg; the site labels it "AI illustration".
Without a key it does nothing, and stories without a picture show as text, as before.

The prompt asks for a clearly illustrated, non-photographic image with no text, no real faces and no
flying saucers: on a UFO site a realistic picture would look like evidence.
"""
import base64, io, json, os, sys, time, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NEWS = os.path.join(ROOT, "data", "news.json")
OUT = os.path.join(ROOT, "assets", "illos")
KEY = os.environ.get("GEMINI_API_KEY", "").strip()
# cheapest first ($0.0336 per 1K image each, Google pricing Dec 25 2026); the next one is tried if a model is
# unavailable to this key. gemini-3.1-flash-image ($0.067) is the last resort. gemini-2.5-flash-image is left out:
# it is deprecated and shuts down March 15, 2027.
MODELS = [m for m in os.environ.get("GEMINI_IMAGE_MODELS", "gemini-3.1-flash-lite-image,gemini-nano-banana-2.1,gemini-nano-banana-3,gemini-3.1-flash-image").split(",") if m]
MAX_PER_RUN = int(os.environ.get("MAX_ILLUSTRATIONS", "8"))  # a cap on spend per run
SCENES = {
    "congress": "a government or legislative setting, such as a capitol building, hearing room or stacks of bills",
    "records": "declassified documents, files, archives or redacted pages",
    "sightings": "a night sky with distant unexplained lights, seen from the ground or from an aircraft",
    "claims": "an investigative mood: a dim room, a recorder, a notebook or radar screen",
    "international": "a globe, a map or embassies, showing several countries",
    "science": "scientific instruments, a laboratory, telescopes or sensor data",
}
STYLE = ("Editorial illustration for a news website, wide 16:9. Style: flat, minimal, modern vector illustration with subtle "
         "grain and soft glow; a deep night-violet palette (near-black #121017 background, violet #b49cff and lavender "
         "accents, a little warm contrast). Clearly an illustration, never photorealistic. No text, letters, numbers, "
         "logos or watermarks. No recognizable real people: any person is an anonymous silhouette. No flying saucers or "
         "classic UFO shapes; unexplained objects appear only as small glowing points of light.")


def prompt(n):
    return f"{STYLE}\nScene: {SCENES.get(n['k'], SCENES['sightings'])}.\nThe story: {n['h']}"


def call(model, text):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    bodies = [  # the API has named the image options two ways; try the newer one first
        {"responseModalities": ["IMAGE"], "responseFormat": {"image": {"aspectRatio": "16:9"}}},
        {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "16:9"}},
    ]
    last = None
    for gc in bodies:
        req = urllib.request.Request(url, data=json.dumps({"contents": [{"parts": [{"text": text}]}], "generationConfig": gc}).encode(),
                                     headers={"x-goog-api-key": KEY, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.load(r)
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 400: continue  # wrong option names: try the other shape
            raise
        for c in data.get("candidates", []):
            for p in c.get("content", {}).get("parts", []):
                inl = p.get("inlineData") or p.get("inline_data")
                if inl and inl.get("data") and not p.get("thought"):
                    return base64.b64decode(inl["data"])
        raise RuntimeError(f"no image in response: {json.dumps(data)[:300]}")
    raise last


def save(raw, path):
    from PIL import Image
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    w, h = im.size  # crop to 16:9, then fit 1280x720
    if w / h > 16 / 9:
        nw = round(h * 16 / 9); im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = round(w * 9 / 16); im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    im = im.resize((1280, 720), Image.LANCZOS)
    im.save(path, "JPEG", quality=82, progressive=True)


def main():
    if not KEY:
        print("No GEMINI_API_KEY; skipping AI illustrations."); return
    os.makedirs(OUT, exist_ok=True)
    news = json.load(open(NEWS, encoding="utf-8"))
    todo = [n for n in news if not os.path.exists(os.path.join(OUT, f"news-{n['id']}.jpg"))][:MAX_PER_RUN]
    models = list(MODELS)
    for n in todo:
        while models:
            try:
                save(call(models[0], prompt(n)), os.path.join(OUT, f"news-{n['id']}.jpg"))
                print(f"{n['id']}: made with {models[0]}")
                break
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "replace")[:300]
                if e.code in (403, 404):  # model not available to this key: try the next one
                    print(f"{models[0]} unavailable ({e.code}): {msg}", file=sys.stderr); models.pop(0); continue
                print(f"{n['id']}: HTTP {e.code}: {msg}", file=sys.stderr); break
            except Exception as e:
                print(f"{n['id']}: {e}", file=sys.stderr); break
        time.sleep(2)
    if not models:
        sys.exit("No image model worked with this key.")


if __name__ == "__main__":
    main()
