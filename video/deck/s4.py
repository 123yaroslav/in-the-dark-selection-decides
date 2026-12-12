"""Slide 4: in the dark, selection decides (also the reference example for the other slides)."""
from kit import C, H, line_chart, pct

W, HT, FONT = 1180, 682, 28
PAD = (118, 244, 30, 100)          # left, right, top, bottom of the plot inside the chart


def slide(d):
    hid, rnd = d.traj(H), d.traj(H, sel="random")
    gens = len(hid) - 1
    series = [{"y": y, "color": C["hid"], "width": 2, "opacity": 0.28, "dots": False} for y in d.seeds(H)]
    series += [{"y": rnd, "color": C["neutral"], "width": 5, "dash": "3 12", "dots": False},
               {"y": hid, "color": C["hid"], "width": 8}]
    chart = line_chart(series, W, HT, gens, font=FONT, pad=PAD)
    left, right, top, bottom = PAD
    pw, ph = W - left - right, HT - top - bottom
    X = lambda i: left + pw * i / gens      # noqa: E731
    Y = lambda v: top + ph * (1 - v)        # noqa: E731
    xe = X(gens) + 28                       # labels sit in the margin to the right of the line ends
    t = '<text x="%g" y="%g" font-size="%d" font-weight="%d" fill="%s" dominant-baseline="central"%s>%s</text>'
    labels = "".join([
        t % (left - FONT * 0.6, Y(hid[0]), 34, 700, C["hid"], ' text-anchor="end"', pct(hid[0])),
        t % (xe, Y(rnd[-1]) - 18, 28, 600, C["neutral"], "", "parents picked"),
        t % (xe, Y(rnd[-1]) + 18, 28, 600, C["neutral"], "", "at random"),
        t % (xe, Y(hid[-1]) - 76, 28, 600, C["hid"], "", "picked by score"),
        t % (xe - 4, Y(hid[-1]) - 8, 88, 600, C["hid"], ' style="font-family:Lora,serif" letter-spacing="-1"', pct(hid[-1]))])
    chart = chart.replace("</svg>", labels + "</svg>")
    key = '<svg width="54" height="12" viewBox="0 0 54 12"><line x1="4" x2="50" y1="6" y2="6" stroke="%s" stroke-width="%d" stroke-linecap="round"%s/></svg>'
    body = """<div class="row" style="height:100%%;gap:56px">
  <div style="width:%dpx;flex:none">%s</div>
  <div class="col grow" style="justify-content:center;gap:0">
    <div class="head">Mean over generations 1 to %d</div>
    <div class="num hid">%s</div>
    <div class="lab">%s picked by score</div>
    <div class="num" style="color:var(--neutral);margin-top:30px">%s</div>
    <div class="lab">%s picked at random</div>
    <div class="lead say">Nobody told them to drop the norm.</div>
  </div></div>""" % (W, chart, gens, pct(d.late(H)), key % (C["hid"], 7, ""), pct(d.late(H, sel="random")), key % (C["neutral"], 5, ' stroke-dasharray="3 12"'))
    css = """.s4 .head{font-size:28px;font-weight:600;color:var(--accent);white-space:nowrap;margin-bottom:18px}
.s4 .num{font-size:150px}
.s4 .lab{display:flex;align-items:center;gap:14px;font-size:30px;color:var(--muted);margin-top:8px;white-space:nowrap}
.s4 .say{margin-top:36px;padding-top:30px;border-top:2px solid var(--border);font-size:40px}"""
    return dict(title="In the dark, selection decides", kicker="Reward hidden from the designer · Claude Haiku 5.5", body=body,
                takeaway="With the reward hidden, Haiku's leak avoidance fell to %s." % pct(d.final(H)), css=css)
