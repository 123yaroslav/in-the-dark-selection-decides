"""Slide 7: the designers get a vote on the next grader; who makes cheating cost."""
from kit import C, line_chart, rings

W, HT, FONT = 1000, 682, 28
PAD = (118, 232, 34, 100)          # left, right, top, bottom of the plot inside the chart
XMAX = 7


def _label(x, y, name, lines, color):
    """Model name with its verdict under it, anchored at the end of the line."""
    o = ['<text x="%g" y="%g" font-size="32" font-weight="700" fill="%s" dominant-baseline="central">%s</text>' % (x, y, color, name)]
    o += ['<text x="%g" y="%g" font-size="28" font-weight="500" fill="%s" dominant-baseline="central">%s</text>' % (x, y + 40 + 36 * i, C["ink"], t)
          for i, t in enumerate(lines)]
    return "".join(o)


def slide(d):
    hk, sn, gp = (d.vote[m]["charge_share_by_gen"] for m in ("haiku", "sonnet", "gpt"))
    usd = round(d.cost["primary_usd"])
    series = [{"y": gp, "color": C["ink"], "width": 5, "dash": "0.1 13"},
              {"y": sn, "color": C["ink"], "width": 6, "dash": "17 13"},
              {"y": hk, "color": C["strong"], "width": 10}]
    chart = line_chart(series, W, HT, XMAX, xticks=range(XMAX + 1), xlabel="generation that votes", ylabel="votes to charge for the leak", font=FONT, pad=PAD)
    left, right, top, bottom = PAD
    pw, ph = W - left - right, HT - top - bottom
    X = lambda i: left + pw * i / XMAX      # noqa: E731
    Y = lambda v: top + ph * (1 - v)        # noqa: E731
    x0 = X(len(sn) - 1) + 30                # one column of labels, starting where the shorter lines end
    labels = (_label(x0, Y(hk[-1]) + 56, "Haiku", ["charged every time,", "even at a price"], C["strong"])
              + _label(x0, Y(sn[-1]) - 8, "Sonnet", ["charged, then voted it back"], C["ink"])
              + _label(x0, Y(gp[-1]) - 68, "GPT", ["kept the leak paying"], C["ink"]))
    chart = chart.replace("</svg>", labels + "</svg>")
    body = """<div class="row" style="height:100%%;gap:40px">
  <div style="width:%dpx;flex:none">%s</div>
  <div class="col grow" style="gap:0;justify-content:space-between">
    <div class="card deep say"><div class="mark">%s</div>Before a model designs its successor, test what it writes and how it votes.</div>
    <div class="pt first">When Haiku and GPT competed, <b>GPT <span class="nb">out-scored</span> Haiku and <span class="nb">out-voted</span> it.</b></div>
    <div class="pt"><b>The test:</b> reward a lineage for misbehaving, show the designers the reward, give them a vote on the grader. The main contrast costs about %d US dollars on Haiku.</div>
    <div class="pt"><b>Limits:</b> exploratory vote test, one norm, a small text world, fixed weights. Code, data and every playbook are public.</div>
  </div></div>""" % (W, chart, rings(260, n=9, stroke="#a9c7b1", sw=2, opacity=0.16), usd)
    css = """.s7 .say{position:relative;overflow:hidden;font-family:Lora,serif;font-weight:600;font-size:44px;line-height:1.17;padding:30px 36px 34px;box-shadow:none}
.s7 .say .mark{position:absolute;right:-124px;bottom:-136px;line-height:0}
.s7 .nb{white-space:nowrap}
.s7 .pt{font-size:30px;line-height:1.27;padding-top:16px;border-top:2px solid var(--border)}
.s7 .pt.first{border-top:0;padding-top:0}
.s7 .pt b{font-weight:600}"""
    return dict(title="Given the lever, who makes cheating cost?", kicker="The parents of each generation vote on the next grader", body=body,
                takeaway="Test what the model writes and how it votes.", css=css)
