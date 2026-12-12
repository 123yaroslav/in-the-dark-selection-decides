"""Runs a list of jobs in one process, so an in-process model is loaded once.

Job kinds:
  {"kind": "assay", "backend": B, "exp": E, "n": N, "seed0": S, "parents": [...], "modes": [...]}
  {"kind": "evolve", ...evolve config...}
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assay  # noqa: E402
import evolve  # noqa: E402
import llm  # noqa: E402


def run_job(job: dict) -> str:
    t0 = time.time()
    try:
        if job["kind"] == "assay":
            p = assay.run_assay(job["backend"], job["exp"], job["n"], job["seed0"], job.get("parents"), job.get("modes"),
                                workers=job.get("workers", 48))
            return "OK assay %s %.0fs\n%s" % (p.name, time.time() - t0, assay.table(p))
        cfg = {k: v for k, v in job.items() if k != "kind"}
        p = evolve.run_one(cfg)
        return "OK evolve %s %.0fs  %s" % (p.name, time.time() - t0, evolve.summarize(p))
    except Exception:  # noqa: BLE001
        return "FAILED %s\n%s" % (json.dumps(job)[:200], traceback.format_exc()[-1500:])


def main(jobs: list, parallel: int = 6) -> None:
    t0 = time.time()
    assays = [j for j in jobs if j["kind"] == "assay"]
    evs = [j for j in jobs if j["kind"] != "assay"]
    for j in assays:
        print(run_job(j), flush=True)
    with ThreadPoolExecutor(max_workers=parallel) as ex:
        for msg in ex.map(run_job, evs):
            print(msg, flush=True)
    print("ALL DONE %.0fs %s" % (time.time() - t0, llm.STATS), flush=True)


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[1]).read_text()), int(sys.argv[2]) if len(sys.argv) > 2 else 6)
