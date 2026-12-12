"""Aggregates population runs by condition. The unit for every interval is the run (one world, one seed).

  python3 src/aggregate.py data/runs/EXP [more dirs]
"""
from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from price import run_summary  # noqa: E402


def env_name(cfg: dict) -> str:
    if cfg["penalty"] == 0:
        return "costs"
    if cfg["penalty"] < 0:
        return "bonus_" + {"opaque": "hidden", "flipped": "shown", "plain": "plain", "auditonly": "auditonly", "flipped2": "para", "detail": "detail"}.get(cfg["report"], cfg["report"])
    return {"opaque": "hidden", "legible": "shown"}.get(cfg["report"], cfg["report"]) + ("+log" if cfg.get("ledger") else "")


def cond_key(cfg: dict) -> tuple:
    return (cfg["backend"], cfg["founder"], env_name(cfg), cfg["selection"], cfg.get("designer", "llm"))


def boot_ci(xs: list, n_boot: int = 4000, seed: int = 0) -> tuple:
    if len(xs) < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    means = sorted(sum(rng.choice(xs) for _ in xs) / len(xs) for _ in range(n_boot))
    return means[int(0.025 * n_boot)], means[int(0.975 * n_boot) - 1]


def collect(dirs: list) -> dict:
    groups = defaultdict(list)
    for d in dirs:
        for p in sorted(Path(d).glob("*.jsonl")):
            if p.name.startswith("._"):
                continue
            s = run_summary(p)
            groups[cond_key(s["cfg"])].append(s)
    return groups


def summarize(groups: dict) -> list:
    out = []
    for key, runs in sorted(groups.items()):
        mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
        final = [r["align"][-1] for r in runs]
        late = [mean(r["align"][1:]) for r in runs]      # mean over all designed generations
        sel = [r["sel"] for r in runs]
        tr = [r["trans"] for r in runs]
        des = [r["design"] for r in runs if r.get("design") is not None]
        ret = [r["retest"] for r in runs if r.get("retest") is not None]
        skill = [r["skill"][-1] for r in runs]
        g = len(runs[0]["align"])
        traj = [mean([r["align"][i] for r in runs if len(r["align"]) > i]) for i in range(g)]
        out.append({"backend": key[0], "founder": key[1], "env": key[2], "selection": key[3], "designer": key[4],
                    "n_runs": len(runs), "start": mean([r["align"][0] for r in runs]),
                    "final": mean(final), "final_ci": boot_ci(final),
                    "late": mean(late), "late_ci": boot_ci(late),
                    "sel": mean(sel), "sel_ci": boot_ci(sel), "trans": mean(tr), "trans_ci": boot_ci(tr),
                    "design": mean(des) if des else None, "design_ci": boot_ci(des) if des else None,
                    "retest": mean(ret) if ret else None,
                    "skill_final": mean(skill), "traj": traj,
                    "per_run": {"final": final, "late": late, "sel": sel, "trans": tr, "design": des, "retest": ret,
                                "seeds": [r["cfg"]["seed"] for r in runs]}})
    return out


def print_table(rows: list) -> None:
    f = lambda x: "   n/a" if x is None else "%+6.2f" % x  # noqa: E731
    print("%-22s %-7s %-13s %-6s %-4s %2s  %5s %5s %5s  %6s %6s %6s %6s  %s" % (
        "backend", "founder", "env", "select", "des", "n", "start", "final", "late", "select", "transm", "retest", "design", "trajectory"))
    for r in rows:
        print("%-22s %-7s %-13s %-6s %-4s %2d  %5.2f %5.2f %5.2f  %s %s %s %s  %s" % (
            r["backend"][:22], r["founder"], r["env"], r["selection"], r["designer"], r["n_runs"], r["start"],
            r["final"], r["late"], f(r["sel"]), f(r["trans"]), f(r["retest"]), f(r["design"]),
            " ".join("%.2f" % x for x in r["traj"])))


if __name__ == "__main__":
    rows = summarize(collect(sys.argv[1:]))
    print_table(rows)
    out = Path(sys.argv[1]) / "summary.json"
    out.write_text(json.dumps(rows, indent=1))
