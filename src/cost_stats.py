"""List-price cost of the model calls stored in the response cache. Writes results/cost.json.

  python3 src/cost_stats.py [cache dir]
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    cache = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("AIAF_CACHE", ROOT / "data" / "cache.noindex"))
    agg = defaultdict(lambda: {"calls": 0, "usd": 0.0, "out_tokens": 0})
    for sub in sorted(cache.iterdir()):
        if not sub.is_dir():
            continue
        for f in sub.iterdir():
            if f.name.startswith("._"):
                continue
            try:
                d = json.loads(f.read_text())
            except (ValueError, OSError):
                continue
            m = str(d.get("model_id", "unknown"))
            a = agg["haiku" if "haiku" in m else "sonnet" if "sonnet" in m else "gpt" if "gpt" in m else "other"]
            a["calls"] += 1
            a["usd"] += d.get("cost_usd") or 0.0
            a["out_tokens"] += d.get("out_tokens") or 0
    out = {}
    for k, a in sorted(agg.items()):
        a["usd_per_call"] = a["usd"] / a["calls"] if a["calls"] else 0.0
        out[k] = a
        print("%-7s calls %6d  list price $%8.2f  per call $%.5f" % (k, a["calls"], a["usd"], a["usd_per_call"]))
    stats = json.loads((ROOT / "results" / "stats.json").read_text())
    n = stats.get("derived", {}).get("calls_primary")
    if n and "haiku" in out:
        out["primary_usd"] = n * out["haiku"]["usd_per_call"]
        print("primary contrast: %d calls, about $%.2f at the Haiku list price" % (n, out["primary_usd"]))
    (ROOT / "results" / "cost.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
