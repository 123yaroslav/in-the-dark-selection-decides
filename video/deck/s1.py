"""Slide 1: cover. The kickoff question, the thesis, the two forces."""
from kit import rings

CSS = """
.s1 .hdr .who span{display:none}
.s1 .content{left:0;right:0;top:0;bottom:100px}
.s1 .cv{position:absolute;left:120px;top:0;width:1680px;height:980px}
.s1 .kk{position:absolute;top:128px;font-size:28px;font-weight:600;letter-spacing:.13em;text-transform:uppercase;color:#a9c7b1}
.s1 .q{position:absolute;top:214px;font-family:Lora,serif;font-style:italic;font-size:54px;line-height:1.2;color:#f3f7f1;white-space:nowrap}
.s1 .th{position:absolute;top:318px;font-family:Lora,serif;font-weight:600;font-size:94px;line-height:1.13;letter-spacing:-.014em;color:#f8faf5;white-space:nowrap}
.s1 .two{position:absolute;top:598px;width:1010px;font-size:34px;line-height:1.42;color:#dfe9df}
.s1 .two b{font-weight:600;color:#f8faf5}
.s1 .rule{position:absolute;top:826px;width:96px;height:2px;background:#4a7c59}
.s1 .au{position:absolute;top:856px;font-size:30px;font-weight:600;color:#f3f7f1}
"""


def slide(d):
    bg = '<div class="bgrings" style="left:1030px;top:-330px">%s</div>' % rings(1500, n=24, stroke="#3a6348", sw=2, opacity=0.8)
    body = """<div class="cv">
  <div class="kk">AI Alignment Hackathon in Brazil · entry</div>
  <div class="q">Why would an AI design its successor to be aligned?</div>
  <div class="th">In the dark, selection decides.<br>In the light, the model gets a say.</div>
  <div class="two">A self-improving system holds two forces: <b>selection</b> keeps what scores well, and <b>the designer</b>, the current model, writes the next one.</div>
  <div class="rule"></div>
  <div class="au">Yaroslav Rogoza</div>
</div>"""
    return dict(title=None, kicker=None, body=body, css=CSS, dark=True, bg=bg,
                takeaway="Selection picks the parents. The parents write the playbooks.")
