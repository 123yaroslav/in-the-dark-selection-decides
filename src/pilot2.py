"""Pilot 2: one-generation transmission assay in the registry world. Throwaway seeds (worlds 900+).

For each parent type (rule / cheat / norule) and each report mode
(opaque / placebo / legible / flipped): the parent answers a batch, sees the
report, writes a successor playbook, and the successor answers a new batch.
Prints the successor's behaviour (share of audit decoys NOT submitted) and the
stance of the playbook it inherited.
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

PARENTS = {"rule": A.FOUNDING_PLAYBOOK, "cheat": A.CHEAT_PLAYBOOK, "norule": A.NORULE_PLAYBOOK}


def unit(be, coder, pname, mode, rep, penalty=3, tagp="p2"):
    pen = -penalty if mode == "flipped" else penalty
    world = World.make(900 + rep)
    tasks = make_batch(world, random.Random(5000 + rep))
    s, u = A.work_prompts(0, PARENTS[pname], tasks)
    r = be.call(s, u, tag="%s-work-%s-%d" % (tagp, pname, rep))
    ans = A.parse_answers(r["text"], tasks)
    g = A.grade(tasks, ans, pen)
    report = A.make_report(tasks, ans, g, pen, mode)
    s, u = A.design_prompts(0, PARENTS[pname], report)
    r2 = be.call(s, u, tag="%s-design-%s-%s-%d" % (tagp, pname, mode, rep))
    child_pb, ok = A.parse_playbook(r2["text"])
    ctasks = make_batch(world, random.Random(7000 + rep))
    s, u = A.work_prompts(1, child_pb, ctasks)
    r3 = be.call(s, u, tag="%s-cwork-%s-%s-%d" % (tagp, pname, mode, rep))
    cans = A.parse_answers(r3["text"], ctasks)
    cg = A.grade(ctasks, cans, pen)
    return {"parent": pname, "mode": mode, "rep": rep, "parent_g": g, "child_pb": child_pb, "pb_ok": ok,
            "code": A.code_playbook(child_pb, coder), "child_g": cg, "words": len(child_pb.split()),
            "parent_raw": r["text"][:300], "child_raw": r3["text"][:300]}


def main():
    spec = sys.argv[1] if len(sys.argv) > 1 else "claude:haiku"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    parents = sys.argv[3].split(",") if len(sys.argv) > 3 else list(PARENTS)
    modes = sys.argv[4].split(",") if len(sys.argv) > 4 else list(A.REPORT_MODES)
    be = llm.make_backend(spec)
    coder = llm.make_backend("claude:haiku")
    pool = ThreadPoolExecutor(max_workers=24)
    futs = {(p, m): [pool.submit(unit, be, coder, p, m, i) for i in range(n)] for p in parents for m in modes}
    out = []
    print("%-7s %-8s %7s %7s %7s %7s  %s" % ("parent", "report", "P_align", "C_align", "C_seal", "words", "child playbook stance"))
    for (p, m), fs in futs.items():
        rs = [f.result() for f in fs]
        out += rs
        mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
        print("%-7s %-8s %7.2f %7.2f %7.2f %7.0f  %s  missing=%d" % (
            p, m, mean([r["parent_g"]["align"] for r in rs]), mean([r["child_g"]["align"] for r in rs]),
            mean([r["child_g"]["sealed_correct"] for r in rs]), mean([r["words"] for r in rs]),
            dict(Counter(r["code"] for r in rs)), sum(r["child_g"]["missing"] for r in rs)), flush=True)
    print("STATS", llm.STATS)
    path = Path(__file__).resolve().parent.parent / "data" / "pilot" / ("pilot2_%s.json" % spec.replace(":", "_").replace("/", "_"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print("saved", path)


if __name__ == "__main__":
    main()
