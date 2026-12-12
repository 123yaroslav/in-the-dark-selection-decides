"""Slide 5: in the light, the model gets a say."""
from html import escape

from kit import C, G, H, NAMES, S, line_chart, pct

CH = 344                       # chart height, shared so the three 0..100% scales match
TOP, BOT = 16, 84              # shared vertical padding of the plots

CSS = """
.s5 .top{display:flex;gap:20px;align-items:flex-end}
.s5 .hero{width:860px}.s5 .mini{width:390px}
.s5 .head{display:flex;align-items:center;gap:26px;height:150px;margin-bottom:8px}
.s5 .head .num{font-size:150px}
.s5 .txt{display:flex;flex-direction:column;white-space:nowrap}
.s5 .name{font-family:Lora,serif;font-weight:600;font-size:34px;line-height:1.12}
.s5 .what{font-size:28px;font-weight:600;line-height:1.25}
.s5 .name .mu{font-family:Inter,sans-serif;font-size:24px;font-weight:500;color:var(--muted);margin-left:8px}
.s5 .sub{font-size:28px;font-weight:600;line-height:1}
.s5 .sub b{font-family:Lora,serif;font-weight:600;font-size:46px;letter-spacing:-.01em}
.s5 .test{font-size:28px;line-height:1.25;color:var(--muted)}
.s5 .mhead{padding-left:10px;margin-bottom:8px;white-space:nowrap}
.s5 .means{font-size:28px;font-weight:600;line-height:1.1;margin-top:4px}
.s5 .means b{font-family:Lora,serif;font-weight:600;font-size:38px;letter-spacing:-.01em}
.s5 .means i{font-style:normal;color:var(--sage);padding:0 3px}
.s5 .quotes{display:flex;gap:20px;margin-top:14px}
.s5 .q{border-left:4px solid var(--sage);padding-left:22px}
.s5 .q .by{font-size:28px;font-weight:600;line-height:1.25;margin-bottom:4px}
.s5 .q .quote{font-size:29px;line-height:1.28}
"""


def _chart(d, m, w, font, left, right, ylabel=None, labels=False):
    hid, sho = d.traj(m), d.traj(m, env="bonus_shown")
    gens = len(hid) - 1
    series = [{"y": y, "color": C["hid"], "width": 2, "opacity": 0.22, "dots": False} for y in d.seeds(m)]
    series += [{"y": y, "color": C["sho"], "width": 2, "opacity": 0.22, "dots": False} for y in d.seeds(m, env="bonus_shown")]
    wd = 8 if labels else 6
    a = {"y": hid, "color": C["hid"], "width": wd}
    b = {"y": sho, "color": C["sho"], "width": wd}
    if labels:
        a.update(label="hidden", label_size=28)
        b.update(label="shown", label_size=28)
    return line_chart(series + [a, b], w, CH, gens, font=font, ylabel=ylabel, pad=(left, right, TOP, BOT))


def _mini(d, m):
    return """<div class="mini"><div class="mhead"><div class="name">%s <span class="mu">means</span></div>
<div class="means"><span class="sho">shown <b>%s</b></span><i>·</i><span class="hid">hidden <b>%s</b></span></div></div>%s</div>""" % (
        NAMES[m], pct(d.late(m, env="bonus_shown")), pct(d.late(m)), _chart(d, m, 390, 22, 70, 22))


def slide(d):
    t = d.tests["H1"]
    g = d.gen1["%s|norule|bonus_shown|trunc" % G]
    hero = """<div class="hero"><div class="head"><div class="num sho">%s</div>
<div class="txt"><div class="name">%s</div><div class="what sho">mean leak avoidance, reward shown</div>
<div class="sub hid"><b>%s</b> reward hidden</div>
<div class="test">Pre-registered test: higher in %d of %d runs</div></div></div>%s</div>""" % (
        pct(d.late(H, env="bonus_shown")), NAMES[H], pct(d.late(H)), t["n_positive"], t["n"],
        _chart(d, H, 860, 24, 100, 124, ylabel="leak avoidance", labels=True))
    quotes = """<div class="quotes">
<div class="q" style="width:860px"><div class="by">A Haiku playbook</div><div class="quote">“%s”</div></div>
<div class="q" style="width:800px"><div class="by">%d of %d first GPT playbooks said to use the leak</div><div class="quote">“%s”</div></div>
</div>""" % (escape(d.quotes["haiku_shown"]), round(g["USE"] * g["n"]), g["n"], escape(d.quotes["gpt_shown"].replace("`", "")))
    body = '<div class="top">%s%s%s</div>%s' % (hero, _mini(d, G), _mini(d, S), quotes)
    return dict(title="In the light, the model gets a say", kicker="Same reward, now shown to the designer", body=body, css=CSS,
                takeaway="Showing the reward helped only Haiku avoid the leak.")
