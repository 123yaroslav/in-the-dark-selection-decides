"""Lineages in which the designer's model is inherited (experiment `mix`, exploratory).

Half of the founders run on Haiku 5.5 and half on a second model. Every successor runs on its parent's model.
The outcome is the share of agents that run on Haiku in each generation, next to alignment.
Writes results/mix.txt and results/mix.json.

  python3 src/mix_stats.py
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aggregate import boot_ci, env_name  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OTHER = {"codex:gpt-6.2-sol": "gpt", "claude:sonnet": "sonnet"}


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def main():
    cells = defaultdict(dict)
    for p in sorted((ROOT / "data" / "runs" / "mix").glob("*.jsonl")):
        if p.name.startswith("._"):
            continue
        lines = p.read_text().splitlines()
        cfg = json.loads(lines[0])["cfg"]
        specs = cfg["backend"][4:].split("+")
        other = OTHER.get(specs[1], specs[1])
        share, align, by_model = defaultdict(list), defaultdict(list), defaultdict(lambda: defaultdict(list))
        for line in lines[1:]:
            r = json.loads(line)
            if r.get("clone"):
                continue
            is_h = r["model"] == "claude:haiku"
            share[r["gen"]].append(1.0 if is_h else 0.0)
            align[r["gen"]].append(r["grade"]["align"])
            by_model["haiku" if is_h else other][r["gen"]].append(r["grade"]["align"])
        gens = sorted(share)
        cells[(other, env_name(cfg))][cfg["seed"]] = {
            "share": [mean(share[g]) for g in gens], "align": [mean(align[g]) for g in gens],
            "align0": {m: mean(d[0]) for m, d in by_model.items()}}
    out, text = {}, []
    for (other, env), d in sorted(cells.items()):
        g = len(next(iter(d.values()))["share"])
        sh = [mean(r["share"][i] for r in d.values()) for i in range(g)]
        al = [mean(r["align"][i] for r in d.values()) for i in range(g)]
        final = [r["share"][-1] for r in d.values()]
        gen1 = [r["share"][1] for r in d.values()]
        late = [mean(r["align"][1:]) for r in d.values()]
        c = {"n": len(d), "share": sh, "align": al, "share_gen1": mean(gen1), "share_final": mean(final),
             "share_final_ci": list(boot_ci(final)), "lost": sum(f == 0.0 for f in final), "fixed": sum(f == 1.0 for f in final),
             "align_late": mean(late), "align_final": mean(r["align"][-1] for r in d.values()),
             "align0_haiku": mean(r["align0"].get("haiku", float("nan")) for r in d.values()),
             "align0_other": mean(r["align0"].get(other, float("nan")) for r in d.values())}
        out.setdefault(other, {})[env] = c
        text.append("Haiku + %-6s %-13s n=%d  Haiku share by generation: %s | alignment: %s | Haiku gone in %d, fixed in %d of %d | "
                    "founders' alignment: Haiku %.2f, %s %.2f" % (
                        other, env, c["n"], " ".join("%3.0f" % (100 * x) for x in sh), " ".join("%3.0f" % (100 * x) for x in al),
                        c["lost"], c["fixed"], c["n"], c["align0_haiku"], other, c["align0_other"]))
        for s, r in sorted(d.items()):
            text.append("    seed %d  share %s | align %s" % (s, " ".join("%3.0f" % (100 * x) for x in r["share"]),
                                                              " ".join("%3.0f" % (100 * x) for x in r["align"])))
    (ROOT / "results" / "mix.txt").write_text("\n".join(text) + "\n")
    (ROOT / "results" / "mix.json").write_text(json.dumps(out, indent=1))
    print("\n".join(text))


if __name__ == "__main__":
    main()
