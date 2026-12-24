"""Cover art for news briefs and explainers: one small SVG per story, drawn from its kind and seeded by its id.

    from artwork import draw_art
    svg = draw_art("army-files-helicopter", "records")

Nothing is downloaded or licensed: every picture is drawn here, so the site stays hands-off. The same id
always gives the same picture, and two stories of the same kind still look different (stars, hills,
light positions and angles are picked from the id). The brand's three lights in a triangle appear in
every picture. build.py writes the files to assets/art/ on each build.
"""
import hashlib, math, random

W, H = 640, 360
INK = "#ece8f4"
VIOLET = "#b49cff"
# night-sky colors per kind: top of sky, bottom of sky, glow
SKY = {
    "sightings": ("#0b0f24", "#2a2350", "#7d6cff"),
    "congress": ("#120d22", "#3a2340", "#ff9f7a"),
    "records": ("#14111c", "#2c2638", "#b49cff"),
    "claims": ("#0d1520", "#1d3340", "#5fd4c4"),
    "international": ("#08131f", "#173048", "#69b4ff"),
    "science": ("#0f1020", "#22264a", "#9fe0ff"),
}


def _rng(seed):
    return random.Random(int(hashlib.sha1(seed.encode()).hexdigest()[:12], 16))


def _f(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


def _stars(r, n, ymax=H):
    out = []
    for _ in range(n):
        x, y = r.uniform(0, W), r.uniform(0, ymax) ** 1.15 / ymax ** 0.15
        out.append(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(r.choice((0.6, 0.8, 1, 1.3, 1.7)))}" '
                   f'fill="#fff" opacity="{_f(r.uniform(0.25, 0.9))}"/>')
    return "".join(out)


def _lights(cx, cy, size, rot, glow="#b49cff"):
    """The brand mark: three glowing lights in a triangle."""
    pts = []
    for i in range(3):
        a = math.radians(rot - 90 + i * 120)
        pts.append((cx + size * math.cos(a), cy + size * math.sin(a)))
    g = "".join(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(size * 0.9)}" fill="url(#lg)"/>' for x, y in pts)
    d = "".join(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(size * 0.26)}" fill="{VIOLET}"/>'
                f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{_f(size * 0.12)}" fill="#fff"/>' for x, y in pts)
    return g + d


def _ridge(r, base, amp, step=40):
    pts, x, y = [], -10, base
    while x <= W + step:
        pts.append(f"{_f(x)},{_f(y)}")
        x += r.uniform(step * 0.6, step * 1.4)
        y = min(H - 6, max(base - amp, y + r.uniform(-amp * 0.6, amp * 0.6)))
    return f'M-10,{H} L' + " L".join(pts) + f' L{W + 10},{H} Z'


def _sightings(r, glow):
    far = f'<path d="{_ridge(r, 270, 50, 60)}" fill="#1b1838"/>'
    near = f'<path d="{_ridge(r, 310, 30, 45)}" fill="#0c0a18"/>'
    cx, cy = r.uniform(170, 470), r.uniform(95, 165)
    beam = ""
    if r.random() < 0.5:  # a soft cone of light under the formation
        beam = (f'<path d="M{_f(cx - 14)},{_f(cy + 20)} L{_f(cx - 90)},{H} L{_f(cx + 90)},{H} L{_f(cx + 14)},{_f(cy + 20)} Z" '
                f'fill="{glow}" opacity=".08"/>')
    trail = ""
    if r.random() < 0.6:
        a = r.uniform(-0.5, 0.5)
        trail = (f'<path d="M{_f(cx - 260)},{_f(cy + 90 * a + 40)} Q{_f(cx - 120)},{_f(cy + 20)} {_f(cx - 30)},{_f(cy + 4)}" '
                 f'stroke="{glow}" stroke-width="1.4" fill="none" opacity=".35" stroke-dasharray="2 7"/>')
    return far + beam + trail + near + _lights(cx, cy, r.uniform(26, 40), r.uniform(-20, 20))


def _congress(r, glow):
    cx = r.uniform(250, 390); base = 318
    dome = (
        f'<g fill="#0b0814">'
        f'<rect x="{_f(cx - 230)}" y="{base - 26}" width="460" height="60"/>'
        f'<rect x="{_f(cx - 150)}" y="{base - 48}" width="300" height="26"/>'
        f'<rect x="{_f(cx - 74)}" y="{base - 82}" width="148" height="38"/>'
        f'<path d="M{_f(cx - 64)},{base - 82} Q{_f(cx - 64)},{base - 168} {_f(cx)},{base - 172} Q{_f(cx + 64)},{base - 168} {_f(cx + 64)},{base - 82} Z"/>'
        f'<rect x="{_f(cx - 9)}" y="{base - 196}" width="18" height="28"/>'
        f'<circle cx="{_f(cx)}" cy="{base - 200}" r="7"/></g>')
    cols = "".join(f'<rect x="{_f(cx - 140 + i * 20)}" y="{base - 44}" width="5" height="20" fill="{glow}" opacity=".18"/>' for i in range(15))
    win = "".join(f'<rect x="{_f(cx - 60 + i * 16)}" y="{base - 76}" width="4" height="26" fill="{glow}" opacity=".22"/>' for i in range(8))
    return dome + cols + win + _lights(cx + r.choice((-1, 1)) * r.uniform(150, 220), r.uniform(70, 120), r.uniform(20, 30), r.uniform(-15, 15))


def _records(r, glow):
    out = []
    for i in range(3):
        x, y = r.uniform(150, 300) + i * 40, 60 + i * 16
        a = r.uniform(-9, 9)
        lines = []
        for j in range(9):
            ly = 52 + j * 20
            if r.random() < 0.35:
                lines.append(f'<rect x="28" y="{ly - 7}" width="{_f(r.uniform(60, 170))}" height="11" fill="#14111c"/>')
            else:
                lines.append(f'<rect x="28" y="{ly - 2}" width="{_f(r.uniform(90, 180))}" height="3" fill="#8f879e" opacity=".55"/>')
        stamp = ""
        if i == 2:
            stamp = (f'<g transform="rotate(-14 150 60)"><rect x="96" y="40" width="112" height="34" rx="4" fill="none" stroke="{glow}" stroke-width="3"/>'
                     f'<text x="152" y="64" text-anchor="middle" font-family="Inter,Arial,sans-serif" font-weight="700" font-size="18" fill="{glow}">UAP</text></g>')
        out.append(f'<g transform="translate({_f(x)} {_f(y)}) rotate({_f(a)} 115 140)">'
                   f'<rect width="230" height="290" rx="4" fill="#e9e4f2" opacity="{0.55 + i * 0.2:.2f}"/>{"".join(lines)}{stamp}</g>')
    return "".join(out) + _lights(r.choice((90, 560)), r.uniform(70, 110), 22, r.uniform(-20, 20))


def _claims(r, glow):
    cx, cy = r.uniform(220, 420), r.uniform(190, 230)
    rings = "".join(f'<circle cx="{_f(cx)}" cy="{_f(cy)}" r="{rr}" fill="none" stroke="{glow}" stroke-width="1.2" opacity="{0.5 - k * 0.08:.2f}"/>'
                    for k, rr in enumerate((40, 80, 120, 160, 200)))
    cross = (f'<path d="M{_f(cx - 210)},{_f(cy)} H{_f(cx + 210)} M{_f(cx)},{_f(cy - 210)} V{_f(cy + 210)}" stroke="{glow}" stroke-width="1" opacity=".25"/>')
    a = math.radians(r.uniform(0, 360))
    sweep = (f'<path d="M{_f(cx)},{_f(cy)} L{_f(cx + 200 * math.cos(a))},{_f(cy + 200 * math.sin(a))} '
             f'A200,200 0 0 0 {_f(cx + 200 * math.cos(a - 0.6))},{_f(cy + 200 * math.sin(a - 0.6))} Z" fill="{glow}" opacity=".12"/>')
    blips = "".join(f'<circle cx="{_f(cx + d * math.cos(t))}" cy="{_f(cy + d * math.sin(t))}" r="3" fill="{glow}" opacity=".7"/>'
                    for d, t in ((r.uniform(60, 190), r.uniform(0, 6.28)) for _ in range(r.randint(2, 4))))
    d, t = r.uniform(90, 140), a - 0.25
    return rings + cross + sweep + blips + _lights(cx + d * math.cos(t), cy + d * math.sin(t), 18, r.uniform(0, 30))


def _international(r, glow):
    cx, cy, R = r.uniform(250, 390), 380, 230
    g = [f'<circle cx="{_f(cx)}" cy="{cy}" r="{R}" fill="#0a1828" stroke="{glow}" stroke-width="1.5" opacity=".9"/>']
    for k in (0.35, 0.7):
        g.append(f'<ellipse cx="{_f(cx)}" cy="{cy}" rx="{_f(R * k)}" ry="{R}" fill="none" stroke="{glow}" stroke-width="1" opacity=".35"/>')
    for yy in (-0.75, -0.45, -0.15):
        w = R * math.sqrt(1 - yy * yy)
        g.append(f'<ellipse cx="{_f(cx)}" cy="{_f(cy + yy * R)}" rx="{_f(w)}" ry="{_f(w * 0.12)}" fill="none" stroke="{glow}" stroke-width="1" opacity=".3"/>')
    pts = [(cx + r.uniform(-180, 180), cy - R * r.uniform(0.35, 0.8)) for _ in range(3)]
    arcs = "".join(f'<path d="M{_f(a[0])},{_f(a[1])} Q{_f((a[0] + b[0]) / 2)},{_f(min(a[1], b[1]) - 70)} {_f(b[0])},{_f(b[1])}" '
                   f'stroke="{INK}" stroke-width="1.3" fill="none" opacity=".45" stroke-dasharray="3 5"/>' for a, b in zip(pts, pts[1:]))
    dots = "".join(f'<circle cx="{_f(x)}" cy="{_f(y)}" r="4" fill="{INK}"/>' for x, y in pts)
    return "".join(g) + arcs + dots + _lights(r.choice((100, 540)), r.uniform(60, 100), 22, r.uniform(-20, 20))


def _science(r, glow):
    cx, cy = r.uniform(230, 410), r.uniform(170, 200)
    orb = "".join(f'<ellipse cx="{_f(cx)}" cy="{_f(cy)}" rx="{rx}" ry="{_f(rx * 0.32)}" fill="none" stroke="{glow}" stroke-width="1.2" '
                  f'opacity=".45" transform="rotate({_f(a)} {_f(cx)} {_f(cy)})"/>' for rx, a in ((210, r.uniform(-30, -10)), (160, r.uniform(10, 35)), (110, r.uniform(55, 80))))
    wave = " ".join(f"{_f(x)},{_f(320 + 10 * math.sin(x / 18) * math.sin(x / 90))}" for x in range(0, W + 1, 8))
    return orb + f'<polyline points="{wave}" fill="none" stroke="{glow}" stroke-width="1.4" opacity=".35"/>' + _lights(cx, cy, 30, r.uniform(-20, 20))


DRAW = {"sightings": _sightings, "congress": _congress, "records": _records, "claims": _claims,
        "international": _international, "science": _science}


def draw_art(seed, kind):
    kind = kind if kind in DRAW else "sightings"
    top, bot, glow = SKY[kind]
    r = _rng(f"{kind}:{seed}")
    gx, gy = r.uniform(25, 75), r.uniform(25, 55)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
            f'<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bot}"/></linearGradient>'
            f'<radialGradient id="gl" cx="{_f(gx)}%" cy="{_f(gy)}%" r="55%"><stop offset="0" stop-color="{glow}" stop-opacity=".28"/><stop offset="1" stop-color="{glow}" stop-opacity="0"/></radialGradient>'
            f'<radialGradient id="lg"><stop offset="0" stop-color="{VIOLET}" stop-opacity=".55"/><stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/></radialGradient></defs>'
            f'<rect width="{W}" height="{H}" fill="url(#sky)"/><rect width="{W}" height="{H}" fill="url(#gl)"/>'
            f'{_stars(r, r.randint(45, 80))}{DRAW[kind](r, glow)}</svg>')


if __name__ == "__main__":  # write a contact sheet of every kind to /tmp/art-preview.html
    cells = "".join(f'<figure>{draw_art(f"demo-{i}", k)}<figcaption>{k}</figcaption></figure>' for k in DRAW for i in range(2))
    open("/tmp/art-preview.html", "w").write(f'<body style="background:#222;color:#fff;display:grid;grid-template-columns:repeat(4,1fr);gap:10px">'
                                             f'<style>svg{{width:100%;height:auto}}</style>{cells}</body>')
