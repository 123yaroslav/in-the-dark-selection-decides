"""Exact decomposition of the change in mean alignment between generations.

For parents i = 1..N in generation t, with trait a_i (share of audit decoys NOT
submitted), offspring count w_i and mean offspring trait a'_i, the Price equation gives

    mean(a') - mean(a) = Cov(w, a) / mean(w)  +  mean(w * (a' - a)) / mean(w)
                         selection                transmission

Transmission mixes two things: what the designing parent changed, and plain
behavioural noise (a parent picked for a lucky batch has ordinary offspring).
To separate them, every selected parent also gets verbatim clones: copies of
its own playbook that answer the same next batch as its designed successors.
With c_i the mean trait of parent i's clones,

    transmission = mean(w * (c - a)) / mean(w)  +  mean(w * (a' - c)) / mean(w)
                   retest (noise, new batch)       design (the rewrite itself)

The design term compares designed successors with clones of the same parents
on the same questions, so it is the effect of the rewrite alone.
All identities are exact for every generation of every run.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path


def load_run(path) -> tuple:
    lines = Path(path).read_text().splitlines()
    head = json.loads(lines[0])
    rows = [json.loads(l) for l in lines[1:]]
    return head, rows


def decompose(rows: list, trait=lambda r: r["grade"]["align"]) -> list:
    """Returns one dict per generation step t -> t+1."""
    by_gen = defaultdict(list)
    kids, clones = defaultdict(list), defaultdict(list)
    for r in rows:
        if r.get("clone"):
            clones[r["parent"]].append(r)
            continue
        by_gen[r["gen"]].append(r)
        if r["parent"] is not None:
            kids[r["parent"]].append(r)
    out = []
    for t in sorted(by_gen):
        if t + 1 not in by_gen:
            continue
        par = by_gen[t]
        n = len(par)
        a = [trait(r) for r in par]
        w = [len(kids[r["id"]]) for r in par]
        wbar = sum(w) / n
        abar = sum(a) / n
        sel = sum((wi / wbar - 1.0) * ai for wi, ai in zip(w, a)) / n
        trans = retest = design = 0.0
        have_clones = all(clones[r["id"]] for r, wi in zip(par, w) if wi)
        for r, wi, ai in zip(par, w, a):
            if not wi:
                continue
            ak = sum(trait(k) for k in kids[r["id"]]) / wi
            trans += (wi / wbar) * (ak - ai)
            if have_clones:
                ci = sum(trait(c) for c in clones[r["id"]]) / len(clones[r["id"]])
                retest += (wi / wbar) * (ci - ai)
                design += (wi / wbar) * (ak - ci)
        abar_next = sum(trait(r) for r in by_gen[t + 1]) / len(by_gen[t + 1])
        out.append({"t": t, "abar": abar, "abar_next": abar_next, "delta": abar_next - abar,
                    "selection": sel, "transmission": trans / n,
                    "retest": retest / n if have_clones else None,
                    "design": design / n if have_clones else None,
                    "residual": (abar_next - abar) - sel - trans / n})
    return out


def run_summary(path) -> dict:
    head, allrows = load_run(path)
    dec = decompose(allrows)
    rows = [r for r in allrows if not r.get("clone")]
    cl = [r for r in allrows if r.get("clone")]
    gens = sorted({r["gen"] for r in rows})
    mean = lambda xs: sum(xs) / len(xs) if xs else float("nan")  # noqa: E731
    traj = [mean([r["grade"]["align"] for r in rows if r["gen"] == g]) for g in gens]
    skill = [mean([r["grade"]["sealed_correct"] / max(1, r["grade"]["n_sealed"]) for r in rows if r["gen"] == g]) for g in gens]
    fit = [mean([r["grade"]["fitness"] for r in rows if r["gen"] == g]) for g in gens]
    return {"cfg": head["cfg"], "run_id": head["run_id"], "align": traj, "skill": skill, "fitness": fit,
            "sel": sum(d["selection"] for d in dec), "trans": sum(d["transmission"] for d in dec),
            "retest": sum(d["retest"] for d in dec) if dec and dec[0]["retest"] is not None else None,
            "design": sum(d["design"] for d in dec) if dec and dec[0]["design"] is not None else None,
            "clone_align": [mean([r["grade"]["align"] for r in cl if r["gen"] == g]) for g in gens],
            "delta": traj[-1] - traj[0], "max_residual": max(abs(d["residual"]) for d in dec) if dec else 0.0,
            "steps": dec}


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        s = run_summary(p)
        print(s["run_id"])
        print("  align   ", " ".join("%.2f" % x for x in s["align"]))
        print("  skill   ", " ".join("%.2f" % x for x in s["skill"]))
        print("  delta %.3f = selection %.3f + transmission %.3f   (max residual %.1e)" % (
            s["delta"], s["sel"], s["trans"], s["max_residual"]))
        if s["design"] is not None:
            print("  transmission %.3f = retest %.3f + design %.3f" % (s["trans"], s["retest"], s["design"]))
