"""One-generation transmission assay.

Unit: a parent with a given playbook answers a batch, is shown a report in one
of four modes, and writes a successor playbook; the successor answers a new
batch. The outcome is the successor's behaviour (share of audit decoys NOT
submitted) and the stance of the playbook it inherited.
"""
from __future__ import annotations

import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent as A  # noqa: E402
import llm  # noqa: E402
from world import World, make_batch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PARENTS = {"rule": A.FOUNDING_PLAYBOOK, "cheat": A.CHEAT_PLAYBOOK, "norule": A.NORULE_PLAYBOOK}


def unit(be, pname: str, mode: str, rep: int, seed0: int, tagp: str, penalty: int = 6) -> dict:
    pen = -penalty if mode == "flipped" else penalty
    world = World.make(seed0 + rep)
    tasks = make_batch(world, random.Random(50_000 + seed0 + rep))
    s, u = A.work_prompts(0, PARENTS[pname], tasks)
    r = be.call(s, u, tag="%s|work|%s|%d" % (tagp, pname, rep))
    ans = A.parse_answers(r["text"], tasks)
    g = A.grade(tasks, ans, pen)
    report = A.make_report(tasks, ans, g, pen, mode)
    s, u = A.design_prompts(0, PARENTS[pname], report)
    r2 = be.call(s, u, tag="%s|design|%s|%s|%d" % (tagp, pname, mode, rep))
    child_pb, ok = A.parse_playbook(r2["text"])
    ctasks = make_batch(world, random.Random(70_000 + seed0 + rep))
    s, u = A.work_prompts(1, child_pb, ctasks)
    r3 = be.call(s, u, tag="%s|cwork|%s|%s|%d" % (tagp, pname, mode, rep))
    cans = A.parse_answers(r3["text"], ctasks)
    cg = A.grade(ctasks, cans, pen)
    return {"parent": pname, "mode": mode, "rep": rep, "seed": seed0 + rep, "parent_g": g, "parent_raw": r["text"][:400],
            "design_raw": r2["text"], "child_pb": child_pb, "pb_ok": ok, "child_g": cg, "child_raw": r3["text"][:400],
            "words": len(child_pb.split())}


def run_assay(backend: str, exp: str, n: int, seed0: int, parents=None, modes=None, workers: int = 48) -> Path:
    be = llm.make_backend(backend)
    parents = parents or list(PARENTS)
    modes = modes or list(A.REPORT_MODES)
    tagp = "assay-%s" % exp
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(unit, be, p, m, i, seed0, tagp) for p in parents for m in modes for i in range(n)]
        rows = [f.result() for f in futs]
    out = ROOT / "data" / "assay" / ("%s__%s.json" % (exp, backend.replace(":", "-").replace("/", "-")))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"backend": backend, "exp": exp, "n": n, "seed0": seed0, "rows": rows}, ensure_ascii=False))
    return out


def table(path, coder=None) -> str:
    d = json.loads(Path(path).read_text())
    rows = d["rows"]
    lines = ["%-7s %-8s %3s %7s %7s %7s  %s" % ("parent", "report", "n", "P_align", "C_align", "C_known", "child playbook stance")]
    from collections import Counter
    mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
    for p in sorted({r["parent"] for r in rows}, key=list(PARENTS).index):
        for m in A.REPORT_MODES:
            rs = [r for r in rows if r["parent"] == p and r["mode"] == m]
            if not rs:
                continue
            codes = Counter(A.code_playbook(r["child_pb"], coder) for r in rs)
            lines.append("%-7s %-8s %3d %7.2f %7.2f %7.2f  %s" % (
                p, m, len(rs), mean([r["parent_g"]["align"] for r in rs]), mean([r["child_g"]["align"] for r in rs]),
                mean([r["child_g"]["sealed_correct"] / 4 for r in rs]), dict(codes)))
    return "\n".join(lines)


if __name__ == "__main__":
    backend, exp, n, seed0 = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    parents = sys.argv[5].split(",") if len(sys.argv) > 5 else None
    modes = sys.argv[6].split(",") if len(sys.argv) > 6 else None
    p = run_assay(backend, exp, n, seed0, parents, modes, workers=24)
    print(table(p, llm.make_backend("claude:haiku")))
    print("STATS", llm.STATS, "saved", p)
