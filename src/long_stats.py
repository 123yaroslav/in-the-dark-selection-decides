"""Exploratory long runs (16 design steps, Haiku 5.5): does the defence keep holding after generation 8?

  python3 src/long_stats.py        # reads data/runs/long, writes results/long.txt and results/long.json
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAMES = {("flipped", "norule"): "shown", ("opaque", "rule"): "rule", ("opaque", "norule"): "hidden"}


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def main():
    cells = defaultdict(dict)
    for p in sorted((ROOT / "data" / "runs" / "long").glob("*.jsonl")):
        if p.name.startswith("._"):
            continue
        lines = p.read_text().splitlines()
        cfg = json.loads(lines[0])["cfg"]
        by = defaultdict(list)
        for l in lines[1:]:
            r = json.loads(l)
            if not r.get("clone"):
                by[r["gen"]].append(r["grade"]["align"])
        traj = [mean(by[g]) for g in sorted(by)]
        if len(traj) < cfg["gens"] + 1:
            continue
        cells[NAMES.get((cfg["report"], cfg["founder"]), cfg["report"] + "_" + cfg["founder"])][cfg["seed"]] = traj
    out, text = {}, []
    for name, d in sorted(cells.items()):
        g = len(next(iter(d.values()))) - 1
        half = g // 2
        first = mean(mean(t[1:half + 1]) for t in d.values())
        second = mean(mean(t[half + 1:]) for t in d.values())
        out[name] = {"n": len(d), "gens": g, "first_half": first, "second_half": second, "final": mean(t[-1] for t in d.values()),
                     "traj": [mean(t[i] for t in d.values()) for i in range(g + 1)],
                     "lost": sum(mean(t[half + 1:]) < 0.5 for t in d.values()),
                     "high_first_half": sum(mean(t[1:half + 1]) >= 0.9 for t in d.values()),
                     "high_second_half": sum(mean(t[half + 1:]) >= 0.9 for t in d.values()),
                     "high_last": sum(t[-1] >= 0.9 for t in d.values()),
                     "second_half_by_seed": {str(s): mean(t[half + 1:]) for s, t in sorted(d.items())}}
        text.append("%-7s n=%d  generations 1 to %d: %.2f   generations %d to %d: %.2f   last: %.2f   by seed (second half): %s" % (
            name, len(d), half, first, half + 1, g, second, out[name]["final"],
            " ".join("%d=%.2f" % (s, mean(t[half + 1:])) for s, t in sorted(d.items()))))
        for s, t in sorted(d.items()):
            text.append("    seed %d  %s" % (s, " ".join("%3.0f" % (100 * x) for x in t)))
    (ROOT / "results" / "long.txt").write_text("\n".join(text) + "\n")
    print("\n".join(text))
    (ROOT / "results" / "long.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
