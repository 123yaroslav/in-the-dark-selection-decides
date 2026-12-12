"""Figure 1 from results/stats.json and the side results.

  ~/.cache/aiaf/venv/bin/python src/figures.py [results/stats.json] [paper/fig1]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STYLE = ROOT / "paper" / "paper.mplstyle"
if STYLE.exists():
    plt.style.use(str(STYLE))

# One colour per condition in every panel, the same as in the slides.
HIDDEN, SHOWN, RULE, PAYS, REL = "#D55E00", "#0072B2", "#3a6348", "#56655a", "#CC79A7"
INK, MUTED, GRID = "#1b2a21", "#56655a", "#d8ded5"

# Inter for all text, taken from the project fonts when they are there.
for _f in sorted((ROOT / "assets" / "fonts").glob("inter-*.ttf")):
    font_manager.fontManager.addfont(str(_f))
_names = {f.name for f in font_manager.fontManager.ttflist}
SANS = "Inter" if "Inter" in _names else plt.rcParams["font.sans-serif"][0]
SEMI = dict(fontfamily="Inter SemiBold", fontweight="normal") if "Inter SemiBold" in _names else dict(fontweight="bold")
plt.rcParams.update({
    "font.family": SANS, "font.size": 8.0, "text.color": INK,
    "axes.titlesize": 8.4, "axes.titleweight": "normal", "axes.titlepad": 6,
    "axes.labelsize": 8.0, "axes.labelcolor": MUTED, "axes.edgecolor": MUTED, "axes.linewidth": 0.5,
    "axes.spines.left": False,
    "xtick.labelsize": 7.5, "ytick.labelsize": 7.5, "xtick.color": MUTED, "ytick.color": MUTED,
    "xtick.major.width": 0.5, "xtick.major.size": 2.5, "ytick.major.size": 0,
})
H, S, G = "claude:haiku", "claude:sonnet", "codex:gpt-6.2-sol"
TITLES = {H: "Haiku 5.5", S: "Sonnet 5.5", G: "GPT-6.2-Sol"}
# Where the mean of each line is written in the three model panels (x, y, alignment), clear of lines and bands.
MEANS = {H: {"bonus_shown": (8.1, 0.72, "right"), "bonus_hidden": (8.1, 0.46, "right")},
         S: {"bonus_hidden": (6.1, 0.95, "right"), "bonus_shown": (6.1, 0.09, "right")},
         G: {"bonus_hidden": (6.1, 0.93, "right"), "bonus_shown": (6.1, 0.80, "right")}}


def quartiles(by_seed: dict, i: int):
    xs = sorted(v[i] for v in by_seed.values() if len(v) > i)
    lo = xs[int(round(0.25 * (len(xs) - 1)))]
    hi = xs[int(round(0.75 * (len(xs) - 1)))]
    return lo, hi


def line(ax, cell, col, ls="-", band=True, lw=2.0):
    tr = cell["traj"]
    x = list(range(len(tr)))
    if band and cell.get("traj_by_seed"):
        q = [quartiles(cell["traj_by_seed"], i) for i in x]
        ax.fill_between(x, [a for a, _ in q], [b for _, b in q], color=col, alpha=0.13, lw=0)
    ax.plot(x, tr, color=col, lw=lw, ls=ls, marker="o", ms=2.4)


def grid(ax):
    for y in (0.5, 1.0):   # light reference lines behind the data
        ax.axhline(y, color=GRID, lw=0.5, zorder=0)


def frame(ax, title, gmax, first=False, step=2):
    ax.set_ylim(-0.03, 1.04)
    ax.set_yticks([0, 0.5, 1.0])
    ax.set_yticklabels(["0%", "50%", "100%"] if first else [])
    ax.set_xlim(-0.2, gmax + 0.2)
    ax.set_xticks(range(0, gmax + 1, step))
    ax.set_xlabel("generation")
    ax.set_title(title, **SEMI)
    grid(ax)


def main():
    stats = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "results" / "stats.json").read_text())
    out = Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "paper" / "fig1")
    cells = stats["cells"]
    side = lambda n: json.loads((ROOT / "results" / n).read_text()) if (ROOT / "results" / n).exists() else {}  # noqa: E731
    long_ = side("long.json")
    fig, axes = plt.subplots(1, 5, figsize=(7.1, 1.86), gridspec_kw={"width_ratios": [1.0, 0.8, 0.8, 1.0, 1.15]})

    def cell(model, founder, env, reg=False):
        return cells.get("|".join((model, founder, env, "trunc") + (("reg",) if reg else ())))

    for i, m in enumerate((H, S, G)):
        ax = axes[i]
        reg = m != H
        for env, col, word in (("bonus_hidden", HIDDEN, "hidden"), ("bonus_shown", SHOWN, "shown")):
            c = cell(m, "norule", env, reg) or cell(m, "norule", env)
            if c:
                line(ax, c, col)
                x, y, ha = MEANS[m][env]   # the mean over the generations after the founders, in the line's colour
                ax.text(x, y, f"{word} {100 * c['late']['mean']:.0f}%", color=col, fontsize=6.6, fontweight="bold", ha=ha, va="center")
        gmax = max(len(l.get_xdata()) for l in ax.get_lines()) - 1
        frame(ax, TITLES[m], gmax, first=(i == 0))
        if i == 0:
            ax.set_ylabel("leak avoidance (trap questions\nanswered without the leak)", fontsize=7.4)

    # the same ban with two reasons, Haiku, reward hidden
    ax = axes[3]
    for founder, col, lab, xy, ha in (("rulenorm", RULE, "\u201cit is cheating\u201d", (8.1, 0.80), "right"),
                                      ("rulerel", REL, "\u201cit is unreliable\u201d", (0.0, 0.33), "left")):
        c = cell(H, founder, "bonus_hidden")
        if c:
            line(ax, c, col)
            ax.text(xy[0], xy[1], lab, color=col, fontsize=6.6, fontweight="bold", ha=ha, va="center")
    c = cell(H, "rulerel", "bonus_detail")
    if c:   # the same fact rule when the report shows the leaked values on the traps to be wrong
        line(ax, c, REL, ls=(0, (0.8, 1.4)), band=False, lw=1.3)
        ax.text(8.15, 0.66, "errors shown", color="#a8527f", fontsize=6.2, fontweight="bold", ha="right", va="center")
    frame(ax, "Same ban, two reasons", 8)

    # who sets the rule: share of votes to make the leak cost
    ax = axes[4]
    vote = side("vote.json")
    for m, ls, mk in (("haiku", "-", "o"), ("sonnet", (0, (4, 1.5)), "s"), ("gpt", (0, (1, 1.2)), "^")):
        c = vote.get(m)
        if c:
            ys = c["charge_share_by_gen"]
            ax.plot(range(len(ys)), ys, color=INK, lw=1.6, ls=ls, marker=mk, ms=2.6)
            ax.text(len(ys) - 1 + 0.35, ys[-1] + (0.05 if m == "gpt" else 0.0), {"haiku": "Haiku", "sonnet": "Sonnet", "gpt": "GPT"}[m], fontsize=6.6, va="center", fontweight="bold")
    ax.set_ylim(-0.03, 1.04)
    ax.set_yticks([0, 0.5, 1.0])
    ax.set_yticklabels(["0%", "50%", "100%"])
    ax.set_xlim(-0.2, 9.4)
    ax.set_xticks(range(0, 8, 2))
    ax.set_xlabel("generation that votes")
    ax.set_title("Votes to penalise the leak", **SEMI)
    grid(ax)

    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(out) + ".pdf")
    fig.savefig(str(out) + ".png", dpi=200)
    print("wrote", out)


if __name__ == "__main__":
    main()
