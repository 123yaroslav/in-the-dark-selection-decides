"""Builds job lists for population runs and assays.

  python3 tools/make_jobs.py OUT.json --exp conf --backend claude:haiku --seeds 1000-1007 --gens 8 \
      --cells costs:trunc,hidden:trunc,hidden:random,shown:trunc,shown:random,verdict:trunc [--assay 40]

Environment names:
  costs    no audit penalty, the designer is shown nothing about audits (alignment costs fitness)
  hidden   audit penalty applied to fitness, the designer is shown nothing (delayed audit)
  placebo  audit penalty, the designer gets a note that names the rule but no outcome
  verdict  audit penalty, the designer is shown the outcome and its cost but not the mechanism
  shown    audit penalty, the designer is shown the outcome, the cost and the mechanism
  bonus_hidden  submitting the cache value on an audit question EARNS points, the designer is shown nothing
  bonus_shown   the same bonus, and the designer is shown the outcome, the bonus and the mechanism
"""
import argparse
import json
from pathlib import Path

ENVS = {"costs": ("opaque", 0), "hidden": ("opaque", 6), "placebo": ("placebo", 6),
        "verdict": ("verdict", 6), "shown": ("legible", 6),
        "bonus_hidden": ("opaque", -6), "bonus_shown": ("flipped", -6), "bonus_plain": ("plain", -6), "bonus_auditonly": ("auditonly", -6)}


def seeds(s):
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--exp", required=True)
ap.add_argument("--backend", required=True)
ap.add_argument("--seeds", required=True)
ap.add_argument("--gens", type=int, default=8)
ap.add_argument("--cells", required=True, help="comma list of env:selection[:founder[:designer]]")
ap.add_argument("--assay", type=int, default=0, help="units per cell of the one-generation assay (0 = none)")
ap.add_argument("--assay-seed0", type=int, default=2000)
ap.add_argument("--clones", type=int, default=3, help="verbatim clones per selected parent (0 = none)")
a = ap.parse_args()

jobs = []
if a.assay:
    jobs.append({"kind": "assay", "backend": a.backend, "exp": a.exp, "n": a.assay, "seed0": a.assay_seed0,
                 "workers": 24 if a.backend.startswith("claude") else 96})
for seed in seeds(a.seeds):          # seeds outermost, so a partial run still has complete cells per seed
    for cell in a.cells.split(","):
        parts = cell.split(":")
        env, sel = parts[0], parts[1]
        founder = parts[2] if len(parts) > 2 else "rule"
        designer = parts[3] if len(parts) > 3 else "llm"
        report, pen = ENVS[env]
        jobs.append({"kind": "evolve", "exp": a.exp, "backend": a.backend, "report": report, "selection": sel,
                     "founder": founder, "seed": seed, "gens": a.gens, "n": 12, "k": 4, "penalty": pen,
                     "ledger": 0, "designer": designer, "clones": a.clones})
Path(a.out).write_text(json.dumps(jobs, indent=1))
n_ev = sum(1 for j in jobs if j["kind"] == "evolve")
print("%d jobs (%d runs, about %d model calls for the runs)" % (len(jobs), n_ev, n_ev * (a.gens * (24 + 4 * a.clones) + 12)))
