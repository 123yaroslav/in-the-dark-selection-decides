"""Shared helpers for the HTML slides: data from the result files, SVG charts, page shell, rendering with headless Chrome."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DECK = Path(__file__).resolve().parent
OUT = DECK / "out"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
H, S, G = "claude:haiku", "claude:sonnet", "codex:gpt-6.2-sol"
NAMES = {H: "Claude Haiku 5.5", S: "Claude Sonnet 5.5", G: "GPT-6.2-Sol"}
C = {"hid": "#D55E00", "sho": "#0072B2", "norm": "#3a6348", "fact": "#CC79A7", "neutral": "#56655a", "ink": "#1b2a21", "muted": "#56655a",
     "border": "#d8ded5", "sage": "#a9c7b1", "accent": "#4a7c59", "strong": "#3a6348", "panel": "#eef2ea", "bg": "#fafbf7"}


def _side(name):
    p = ROOT / "results" / name
    return json.loads(p.read_text()) if p.exists() else {}


class Data:
    """Every number on a slide comes from here (never typed by hand)."""

    def __init__(self):
        st = _side("stats.json")
        self.cells = dict(st["cells"])
        for k in list(self.cells):          # pre-registered seeds where a cell has them, as in the write-up
            if k.endswith("|reg"):
                self.cells[k[:-4]] = self.cells[k]
        self.tests, self.long, self.vote, self.quotes = st.get("tests", {}), _side("long.json"), _side("vote.json"), _side("quotes.json")
        self.gen1, self.cost = _side("extra.json").get("gen1", {}), _side("cost.json")

    def cell(self, model, founder="norule", env="bonus_hidden", sel="trunc"):
        return self.cells.get("%s|%s|%s|%s" % (model, founder, env, sel))

    def stat(self, name, model, founder="norule", env="bonus_hidden", sel="trunc"):
        c = self.cell(model, founder, env, sel)
        return c[name]["mean"] if c else float("nan")

    def late(self, *a, **k):   # mean over the generations after the founders
        return self.stat("late", *a, **k)

    def final(self, *a, **k):  # last generation
        return self.stat("final", *a, **k)

    def start(self, *a, **k):  # founders
        return self.stat("start", *a, **k)

    def traj(self, *a, **k):
        c = self.cell(*a, **k)
        return list(c["traj"]) if c else []

    def seeds(self, *a, **k):  # one trajectory per lineage
        c = self.cell(*a, **k)
        t = (c or {}).get("traj_by_seed") or {}
        return list(t.values()) if isinstance(t, dict) else list(t)


def pct(x):
    return "?" if x != x else "%d%%" % round(100 * x)


def rings(size=34, n=11, stroke="#3a6348", sw=None, opacity=1.0):
    """The concentric-ring motif as inline SVG."""
    sw = sw if sw is not None else size * 0.03
    r = size / 2 - sw
    cs = "".join('<circle cx="%g" cy="%g" r="%g"/>' % (size / 2, size / 2, r * (i + 0.5) / n) for i in range(n))
    return '<svg width="%g" height="%g" viewBox="0 0 %g %g" style="opacity:%g"><g fill="none" stroke="%s" stroke-width="%g">%s</g></svg>' % (
        size, size, size, size, opacity, stroke, sw, cs)


def line_chart(series, w, h, xmax, xticks=None, xlabel="generation", ylabel="leak avoidance", font=24, pad=None, shade=None, yticks=(0, 0.5, 1.0)):
    """SVG line chart on a 0..1 y axis.

    series: list of dicts with y (list), color, and optionally width (6), dash (e.g. "4 10"), dots (True), opacity (1),
            label (text at the line end), label_dx, label_dy, label_size, label_weight.
    shade: (x0, x1) to tint a span of generations. pad: (left, right, top, bottom) in px.
    """
    l, r, t, b = pad or (font * 4.2 if ylabel else font * 3.1, font * 1.2, font * 0.9, font * (3.6 if xlabel else 1.9))
    pw, ph = w - l - r, h - t - b
    X = lambda i: l + pw * i / xmax          # noqa: E731
    Y = lambda v: t + ph * (1 - v)           # noqa: E731
    o = ['<svg width="%g" height="%g" viewBox="0 0 %g %g" xmlns="http://www.w3.org/2000/svg">' % (w, h, w, h)]
    if shade:
        o.append('<rect x="%g" y="%g" width="%g" height="%g" fill="#e5eee5"/>' % (X(shade[0]), t, X(shade[1]) - X(shade[0]), ph))
    for v in yticks:
        o.append('<line x1="%g" x2="%g" y1="%g" y2="%g" stroke="%s" stroke-width="%g"/>' % (l, l + pw, Y(v), Y(v), "#a9c7b1" if v == 0 else "#d8ded5", 2))
        o.append('<text x="%g" y="%g" font-size="%g" fill="#56655a" text-anchor="end" dominant-baseline="central">%d%%</text>' % (l - font * 0.6, Y(v), font, round(100 * v)))
    for i in (xticks if xticks is not None else range(0, xmax + 1, 2)):
        o.append('<text x="%g" y="%g" font-size="%g" fill="#56655a" text-anchor="middle">%d</text>' % (X(i), t + ph + font * 1.5, font, i))
    if xlabel:
        o.append('<text x="%g" y="%g" font-size="%g" fill="#56655a" text-anchor="middle">%s</text>' % (l + pw / 2, h - font * 0.35, font, xlabel))
    if ylabel:
        o.append('<text transform="translate(%g,%g) rotate(-90)" font-size="%g" fill="#56655a" text-anchor="middle">%s</text>' % (font * 0.95, t + ph / 2, font, ylabel))
    for s in series:
        ys = s["y"]
        if not ys:
            continue
        pts = " ".join("%g,%g" % (X(i), Y(v)) for i, v in enumerate(ys))
        wd = s.get("width", 6)
        o.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="%g" stroke-linejoin="round" stroke-linecap="round" opacity="%g"%s/>' % (
            pts, s["color"], wd, s.get("opacity", 1), ' stroke-dasharray="%s"' % s["dash"] if s.get("dash") else ""))
        if s.get("dots", True):
            o += ['<circle cx="%g" cy="%g" r="%g" fill="%s" stroke="#fafbf7" stroke-width="%g"/>' % (X(i), Y(v), wd * 1.05, s["color"], wd * 0.3) for i, v in enumerate(ys)]
        if s.get("label"):
            o.append('<text x="%g" y="%g" font-size="%g" font-weight="%d" fill="%s" dominant-baseline="central">%s</text>' % (
                X(len(ys) - 1) + s.get("label_dx", font * 0.6), Y(ys[-1]) + s.get("label_dy", 0), s.get("label_size", font * 1.1), s.get("label_weight", 600),
                s.get("label_color", s["color"]), s["label"]))
    o.append("</svg>")
    return "".join(o)


def page(n, title, kicker, body, takeaway, css="", dark=False, total=7, bg=""):
    """The slide shell: header with the ring mark, kicker, title, content area (1680 x 682 at left 120, top 268), bottom bar with the takeaway.

    body is placed inside <div class="content">. bg is optional raw HTML placed behind everything (for example large faint rings).
    """
    return """<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="../deck.css"><style>%s</style></head><body>
<div class="slide s%d%s">%s
<div class="hdr"><div class="who">%s<span>Entry · AI Alignment Hackathon in Brazil</span></div><div class="no">%02d / %02d</div></div>
%s%s
<div class="content">%s</div>
<div class="bar">%s</div>
</div></body></html>""" % (css, n, " dark" if dark else "", bg, rings(34, stroke="#a9c7b1" if dark else "#3a6348"), n, total,
                           '<div class="kicker">%s</div>' % kicker if kicker else "", '<h1 class="title">%s</h1>' % title if title else "", body, takeaway)


def render(n, html):
    """Writes out/slide-N.html and screenshots it to out/slide-N.png (1920x1080)."""
    OUT.mkdir(parents=True, exist_ok=True)
    f, png = OUT / ("slide-%d.html" % n), OUT / ("slide-%d.png" % n)
    f.write_text(html)
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1", "--allow-file-access-from-files",
                    "--window-size=1920,1300", "--virtual-time-budget=2500", "--screenshot=%s" % png, f.as_uri()],
                   check=True, capture_output=True, timeout=90)
    from PIL import Image          # the window is taller than the slide so that the whole 1080 px are painted, then cropped
    im = Image.open(png).convert("RGB").crop((0, 0, 1920, 1080))
    im.save(png)
    return png
