#!/usr/bin/env python3
"""Instagram Reels: turn the day's picture post into a short vertical video.

    python3 social/reels.py ID [BACKGROUND.jpg]   # sample Reel for one draft into assets/ig/samples/

social/instagram.py calls render() when social/config.json has "instagram": {"format": "reel"}.

The Reel is 1080x1920 (9:16), 30 fps, about 8 to 13 seconds, H.264 + AAC in an MP4 with the index at
the front (what Instagram's Reels publishing asks for). It tells the same story as the picture post, in
the order a viewer reads it:
  1. the AI illustration, slowly pushing in, with the kicker ("Jeremy Corbell on Weaponized");
  2. the setup fades in line by line, held long enough to read;
  3. the quote lands as the punchline, with a soft chime;
  4. "Full summary: link in bio" at the end.
"Unverified claim · AI illustration" and the three-dot logo are on screen from the first frame to the last.
All words stay inside the part of the screen Instagram doesn't cover with its buttons and caption.

The sound is our own: a quiet synthesized drone and one chime, made here, so there's nothing licensed
to be muted or claimed. Needs Pillow and the ffmpeg command.
"""
import array, math, os, random, shutil, subprocess, sys, tempfile, wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cards  # noqa: E402

W, H, FPS = 1080, 1920, 30
SR = 48000
# Reels covers the top ~220px (tabs), the bottom ~420px (caption, name, audio) and ~150px on the right (buttons).
LEFT, RIGHT, TOP, BOTTOM = 72, W - 170, 240, H - 430


def _ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def layout(sp):
    """The text layers (RGBA, full-frame) and when each appears; plus the Reel's length and when the quote lands, in seconds."""
    from PIL import Image, ImageDraw
    kicker, headline, _scene, _where, label, sub = sp
    width = RIGHT - LEFT
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))

    subf = cards._font("Inter-Medium.otf", 44)
    sub_lines = cards._wrap(probe, sub, subf, width)
    if len(sub_lines) > 6:
        sub_lines = sub_lines[:6]; sub_lines[-1] = sub_lines[-1].rstrip(",;:.") + " …"
    for size in (96, 88, 80, 72, 66, 60):
        hf = cards._font("Inter-Bold.otf", size)
        head_lines = cards._wrap(probe, headline, hf, width)
        if len(head_lines) <= 5:
            break
    sub_lh, head_lh = 60, int(size * 1.14)
    block = 70 + len(sub_lines) * sub_lh + 44 + len(head_lines) * head_lh
    y0 = max(TOP + 40, BOTTOM - 90 - block)  # sit low, just above the end line and the footer

    layers = []  # (image, start second, fade seconds, rise px)

    def layer():
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        return im, ImageDraw.Draw(im)

    im, d = layer()
    kf = cards._font("Inter-Bold.otf", 34)
    d.rectangle([LEFT, y0, LEFT + 9, y0 + 40], fill=cards.VIOLET)
    d.text((LEFT + 26, y0 + 20), kicker.upper(), font=kf, fill=cards.VIOLET, anchor="lm")
    layers.append((im, 0.3, 0.5, 14))

    y = y0 + 70
    t = 0.8
    words = 0
    for line in sub_lines:
        im, d = layer()
        d.text((LEFT, y), line, font=subf, fill=(214, 208, 228))
        layers.append((im, t, 0.45, 10))
        n = len(line.split())
        words += n
        t += max(0.3, n * 0.15)
        y += sub_lh
    read_sub = 0.6 + words / 4.5  # time to read the setup; Reels viewers read quickly and scroll on
    punch = min(6.5, max(t + 0.5, read_sub))

    y += 44
    im, d = layer()
    for line in head_lines:
        d.text((LEFT, y), line, font=hf, fill=cards.INK); y += head_lh
    layers.append((im, punch, 0.35, 24))
    hold = 1.8 + len(headline.split()) / 4.0
    end_card = punch + hold

    im, d = layer()
    bf = cards._font("Inter-Bold.otf", 36)
    d.text((LEFT, BOTTOM - 40), "Full summary: link in bio", font=bf, fill=cards.VIOLET, anchor="lm")
    layers.append((im, end_card, 0.4, 8))
    total = min(14.0, max(8.0, end_card + 2.0))

    # always on: the footer with the labels and the logo
    im, d = layer()
    fy = BOTTOM + 40
    d.rectangle([LEFT, fy - 38, RIGHT, fy - 35], fill=cards.VIOLET)
    sf = cards._font("Inter-Medium.otf", 28)
    d.text((LEFT, fy), label, font=sf, fill=cards.MUTE, anchor="lm")
    d.text((LEFT, fy + 40), "AI illustration", font=sf, fill=cards.MUTE, anchor="lm")
    _logo(d, RIGHT, fy + 18, 44)
    layers.append((im, 0.0, 0.0, 0))
    return layers, total, punch, y0


def _logo(d, x, y, size):
    f = cards._font("Newsreader-Bold.ttf", size)
    tw = d.textlength("UAPdate", font=f)
    d.text((x, y), "UAPdate", font=f, fill=cards.INK, anchor="rm")
    r, s = size * .13, size * .3
    cx, cy = x - tw - s - 14, y
    for dx, dy in ((0, -s * .55), (-s * .62, s * .5), (s * .62, s * .5)):
        d.ellipse([cx + dx - r, cy + dy - r, cx + dx + r, cy + dy + r], fill=cards.VIOLET)


def fit_background(im):
    """Crop any picture to 9:16 (keeping the top, where the subject usually is) at a little over 1080x1920,
    so the slow push-in never shows an edge."""
    from PIL import Image
    im = im.convert("RGB")
    w, h = im.size
    if w / h > W / H:
        nw = round(h * W / H); im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = round(w * H / W); im = im.crop((0, 0, w, nh))
    return im.resize((int(W * 1.1), int(H * 1.1)), Image.LANCZOS)


def _shade(text_top):
    """Darken from a little above the words down, so they read on any picture."""
    from PIL import Image
    g = Image.new("L", (1, H))
    top, full = max(0, text_top - 360), text_top + 40
    for y in range(H):
        g.putpixel((0, y), 0 if y < top else min(225, int(225 * min(1.0, (y - top) / (full - top)) ** 1.3)))
    return g.resize((W, H))


def soundtrack(path, seconds, chime_at, seed=""):
    """Our own quiet drone (three slow sine layers) with one soft chime when the quote lands. 48 kHz stereo WAV."""
    rnd = random.Random(seed)
    base = rnd.choice((55.0, 58.27, 61.74))  # A1, A#1 or B1, so posts don't all sound the same
    n = int(seconds * SR)
    out = array.array("h")
    fade = int(1.2 * SR)
    two_pi = 2 * math.pi
    chime = int(chime_at * SR)
    for i in range(n):
        t = i / SR
        env = min(1.0, i / fade, (n - i) / fade)
        sw = 0.5 + 0.5 * math.sin(two_pi * 0.11 * t)
        v = (0.34 * math.sin(two_pi * base * t) + 0.20 * math.sin(two_pi * base * 1.5 * t + 1.0) * sw
             + 0.10 * math.sin(two_pi * base * 4.0 * t + 2.0) * (1 - sw) + 0.05 * math.sin(two_pi * base * 6.0 * t) * sw)
        left = right = v * 0.32 * env
        k = i - chime
        if 0 <= k < int(2.5 * SR):
            tk = k / SR
            ce = math.exp(-tk * 2.2) * min(1.0, tk * 200)
            c = (math.sin(two_pi * base * 16 * tk) + 0.5 * math.sin(two_pi * base * 24 * tk) + 0.25 * math.sin(two_pi * base * 40.1 * tk)) * ce * 0.16
            left += c * 1.0; right += c * 0.8
        out.append(int(max(-1, min(1, left)) * 32767)); out.append(int(max(-1, min(1, right)) * 32767))
    with wave.open(path, "wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(SR)
        f.writeframes(out.tobytes())


def render(path, sp, bg, seed=""):
    """Write the Reel to path (.mp4) and its cover (the finished last frame) next to it as <name>-cover.jpg. bg: a PIL image."""
    from PIL import Image
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg isn't installed")
    layers, total, punch, y0 = layout(sp)
    bg = fit_background(bg)
    shade, dark = _shade(y0), Image.new("RGB", (W, H), cards.BG)
    frames = int(total * FPS)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "a.wav")
        soundtrack(wav, frames / FPS, punch, seed)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
               "-i", "-", "-i", wav, "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-preset", "medium",
               "-crf", "21", "-maxrate", "8M", "-bufsize", "16M", "-g", str(FPS * 2), "-x264-params", "open-gop=0",
               "-c:a", "aac", "-b:a", "128k", "-ar", str(SR), "-ac", "2", "-shortest", "-movflags", "+faststart", path]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        bw, bh = bg.size
        last = None
        for i in range(frames):
            t = i / FPS
            z = 1.0 + 0.09 * (i / frames)  # slow push-in
            cw, ch = bw / z, bh / z
            x0, y0 = (bw - cw) / 2, (bh - ch) * 0.3
            fr = bg.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
            fr = Image.composite(dark, fr, shade).convert("RGBA")
            for im, start, fade, rise in layers:
                if t < start:
                    continue
                a = 1.0 if fade == 0 else _ease((t - start) / fade)
                if a >= 1.0 and rise == 0:
                    fr.alpha_composite(im)
                    continue
                lay = im if a >= 1.0 else im.copy()
                if a < 1.0:
                    lay.putalpha(lay.getchannel("A").point(lambda v, a=a: int(v * a)))
                fr.alpha_composite(lay, (0, int(rise * (1 - a))))
            last = fr.convert("RGB")
            ff.stdin.write(last.tobytes())
        ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("ffmpeg couldn't make the Reel")
    cover = path[:-4] + "-cover.jpg"
    last.save(cover, "JPEG", quality=88, progressive=True)
    return cover, total


def main():
    import instagram
    from post_common import HERE, ROOT, load
    from PIL import Image
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    did = sys.argv[1]
    queue = {p["id"]: p for p in load(os.path.join(HERE, "queue.json"), {"posts": []})["posts"]}
    d = queue.get(did) or {"id": did, "kind": "quote", "at": "", "text": ""}
    sp = instagram.spec(d, instagram.episodes())
    if not sp:
        sys.exit(f"{did}: no episode data")
    bg = Image.open(sys.argv[2]) if len(sys.argv) > 2 else instagram.background(sp[2], "9:16", W, H)[0]
    out = os.path.join(ROOT, "assets", "ig", "samples", f"{did}.mp4")
    cover, total = render(out, sp, bg, did)
    print(f"{os.path.relpath(out, ROOT)} ({total:.1f}s), cover {os.path.relpath(cover, ROOT)}")


if __name__ == "__main__":
    main()
