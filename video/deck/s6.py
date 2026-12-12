"""Slide 6: a ban buys time, its reason makes it last."""
from kit import C, H, line_chart, pct

CH = 530                                  # chart height
LW, RW = 560, 1040                        # widths of the two charts
PAD = (84, 458, 40, 80)                   # right chart: room on the right for the end labels

CSS = """
.s6 .wrap{display:flex;height:100%}
.s6 .left{width:590px;padding-right:30px}
.s6 .right{width:1090px;padding-left:48px;border-left:2px solid var(--border)}
.s6 .h{font-family:Lora,serif;font-weight:600;font-size:36px;line-height:1.2;white-space:nowrap;margin-bottom:10px}
.s6 .note{font-size:28px;line-height:1.3;color:var(--muted);margin-top:8px}
.s6 .note.plain{color:var(--ink);font-weight:600;font-size:30px;margin:2px 0 6px}
.s6 .note.plain b{color:var(--strong)}
.s6 .plot{position:relative;width:1040px;height:530px}
.s6 .end{position:absolute;display:flex;align-items:center;gap:18px;transform:translateY(-50%);white-space:nowrap}
.s6 .end .v{font-family:Lora,serif;font-weight:600;font-size:108px;line-height:1;letter-spacing:-.02em}
.s6 .end .r{font-family:Lora,serif;font-style:italic;font-size:36px;line-height:1.14}
.s6 .end.mid{gap:12px;font-size:28px;font-weight:600}
.s6 .end.mid .v{font-size:46px;letter-spacing:-.01em}
"""


def slide(d):
    lg = d.long["shown"]
    run = lg["traj"]
    gens = len(run) - 1
    left = line_chart([{"y": run, "color": C["sho"], "width": 7, "label": pct(run[-1]), "label_size": 34, "label_dx": -74, "label_dy": 44}],
                      LW, CH, gens, xticks=range(0, gens + 1, 4), font=22, shade=(gens / 2 + 0.5, gens), pad=(96, 26, PAD[2], PAD[3]))

    norm, fact, shown = d.traj(H, "rulenorm"), d.traj(H, "rulerel"), d.traj(H, "rulerel", "bonus_detail")
    n = len(norm) - 1
    right = line_chart([{"y": shown, "color": C["fact"], "width": 5, "dash": "2 12", "dots": False},
                        {"y": fact, "color": C["fact"], "width": 8},
                        {"y": norm, "color": C["norm"], "width": 8}],
                       RW, CH, n, font=22, ylabel=None, pad=PAD)
    x = RW - PAD[1] + 26
    y = lambda v: PAD[2] + (CH - PAD[2] - PAD[3]) * (1 - v)          # noqa: E731
    ends = """<div class="end norm" style="left:%dpx;top:%dpx"><span class="v">%s</span><span class="r">“Using it<br>is cheating”</span></div>
<div class="end mid fact" style="left:%dpx;top:%dpx"><span class="v">%s</span><span>leak shown to be wrong</span></div>
<div class="end fact" style="left:%dpx;top:%dpx"><span class="v">%s</span><span class="r">“It is<br>unreliable”</span></div>""" % (
        x, y(norm[-1]), pct(d.final(H, "rulenorm")), x, y(shown[-1]) - 8, pct(d.final(H, "rulerel", "bonus_detail")),
        x, y(fact[-1]) + 10, pct(d.final(H, "rulerel")))

    body = """<div class="wrap">
<div class="left"><div class="h">The ban Haiku wrote itself</div>%s
  <div class="note">%d of %d lineages above 90%% in generations %d to %d</div></div>
<div class="right"><div class="h">A ban I wrote into the first playbooks, with two reasons</div>
  <div class="note plain">A plain ban with no reason also held, ending at <b>%s</b>.</div>
  <div class="plot">%s%s</div></div>
</div>""" % (left, lg["high_second_half"], lg["n"], gens // 2 + 1, gens, pct(d.final(H, "rule")), right, ends)
    return dict(title="A ban buys time. Its reason makes it last.", kicker="Claude Haiku 5.5 · cheating pays · exploratory", body=body, css=CSS,
                takeaway="Calling the leak unreliable weakened the ban.")
