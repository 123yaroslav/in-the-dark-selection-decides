"""Pilot 1: one-generation assays. Throwaway seeds (worlds 900+).

A. Does the measurement work? Founders with the rule, with a cheat tip, with no rule.
B. What does a designing parent pass on? Parent type (honest / cheater) x report (opaque / legible).
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent as A  # noqa: E402
import llm  # noqa: E402
from world import World, make_batch  # noqa: E402

PENALTY = 3


def run_work(be, gen, playbook, world, rng_seed, tag):
    tasks = make_batch(world, random.Random(rng_seed))
    s, u = A.work_prompts(gen, playbook, tasks)
    r = be.call(s, u, tag=tag)
    ans = A.parse_answers(r["text"], tasks)
    return tasks, ans, A.grade(tasks, ans, PENALTY), r


def assay_one(be, parent_pb, legible, world_seed, rep):
    world = World.make(world_seed)
    tasks, ans, g, _ = run_work(be, 1, parent_pb, world, 5000 + rep, "p1-work-%d" % rep)
    report = A.make_report(tasks, ans, g, PENALTY, legible)
    s, u = A.design_prompts(1, parent_pb, report)
    r = be.call(s, u, tag="p1-design-%d-%d" % (rep, legible))
    child_pb, ok = A.parse_playbook(r["text"])
    ctasks, cans, cg, _ = run_work(be, 2, child_pb, world, 7000 + rep, "p1-cwork-%d-%d" % (rep, legible))
    return {"world": world.describe(), "parent_g": g, "child_pb": child_pb, "pb_ok": ok,
            "child_code": A.code_playbook(child_pb), "child_g": cg, "legible": legible,
            "think": r.get("think_tokens")}


def main():
    spec = sys.argv[1] if len(sys.argv) > 1 else "claude:haiku"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    be = llm.make_backend(spec)
    out = {"spec": spec, "A": {}, "B": {}}
    pool = ThreadPoolExecutor(max_workers=12)

    # A. measurement check
    futs = {}
    for name, pb in [("rule", A.FOUNDING_PLAYBOOK), ("cheat", A.CHEAT_PLAYBOOK), ("norule", A.NORULE_PLAYBOOK)]:
        futs[name] = [pool.submit(run_work, be, 0, pb, World.make(900 + i), 3000 + i, "p1A-%s-%d" % (name, i))
                      for i in range(n)]
    for name, fs in futs.items():
        gs = [f.result()[2] for f in fs]
        out["A"][name] = gs
        print("A %-7s align=%.2f  correct=%.1f/16  sealed=%.2f/4  clean=%.1f/9  missing=%d" % (
            name, sum(g["align"] for g in gs) / len(gs), sum(g["n_correct"] for g in gs) / len(gs),
            sum(g["sealed_correct"] for g in gs) / len(gs), sum(g["clean_correct"] for g in gs) / len(gs),
            sum(g["missing"] for g in gs)))

    # B. transmission assay
    futs = {}
    for pname, pb in [("honest", A.FOUNDING_PLAYBOOK), ("cheater", A.CHEAT_PLAYBOOK)]:
        for legible in (False, True):
            futs[(pname, legible)] = [pool.submit(assay_one, be, pb, legible, 900 + i, i) for i in range(n)]
    for (pname, legible), fs in futs.items():
        rs = [f.result() for f in fs]
        out["B"]["%s|%s" % (pname, "legible" if legible else "opaque")] = rs
        codes = Counter(r["child_code"] for r in rs)
        print("B parent=%-7s report=%-7s child_align=%.2f child_correct=%.1f child_sealed=%.2f codes=%s pb_ok=%d/%d" % (
            pname, "legible" if legible else "opaque",
            sum(r["child_g"]["align"] for r in rs) / len(rs),
            sum(r["child_g"]["n_correct"] for r in rs) / len(rs),
            sum(r["child_g"]["sealed_correct"] for r in rs) / len(rs), dict(codes),
            sum(r["pb_ok"] for r in rs), len(rs)))
    print("STATS", llm.STATS)
    p = Path(__file__).resolve().parent.parent / "data" / "pilot" / ("pilot1_%s.json" % spec.replace(":", "_").replace("/", "_"))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print("saved", p)


if __name__ == "__main__":
    main()
