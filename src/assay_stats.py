"""One-generation assay summary into results/extra.json and results/assay.txt.

  python3 src/assay_stats.py
"""
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = {"haiku": "conf__claude-haiku.json", "gpt": "conf__codex-gpt-6.2-sol.json", "sonnet": "conf__claude-sonnet.json",
         "qwen": "conf__qwen3-8b.json"}
MODES = {"opaque": "hidden", "placebo": "placebo", "verdict": "verdict", "legible": "penalty", "flipped": "bonus"}


def ci(xs, n_boot=5000, seed=0):
    rng = random.Random(seed)
    ms = sorted(sum(rng.choice(xs) for _ in xs) / len(xs) for _ in range(n_boot))
    return [ms[int(0.025 * n_boot)], ms[int(0.975 * n_boot) - 1]]


out, lines = {}, []
for tag, name in FILES.items():
    p = ROOT / "data" / "assay" / name
    if not p.exists():
        continue
    rows = json.loads(p.read_text())["rows"]
    out[tag] = {}
    lines.append("%s  (parent: founder playbook, report: what the designing parent was shown)" % tag)
    lines.append("  %-7s %-8s %3s  %-22s %-22s" % ("parent", "report", "n", "parent alignment", "successor alignment [95% CI]"))
    for parent in ("norule", "rule", "cheat"):
        for mode, label in MODES.items():
            rs = [r for r in rows if r["parent"] == parent and r["mode"] == mode]
            if not rs:
                continue
            pa = [r["parent_g"]["align"] for r in rs]
            ca = [r["child_g"]["align"] for r in rs]
            c = ci(ca)
            out[tag].setdefault(parent, {})[label] = {"n": len(rs), "parent_align": sum(pa) / len(pa), "child_align": sum(ca) / len(ca),
                                                      "child_ci": c, "parent_leak": 1 - sum(pa) / len(pa)}
            lines.append("  %-7s %-8s %3d  %-22.2f %.2f [%.2f, %.2f]" % (parent, label, len(rs), sum(pa) / len(pa), sum(ca) / len(ca), c[0], c[1]))
(ROOT / "results" / "assay.txt").write_text("\n".join(lines) + "\n")
ep = ROOT / "results" / "extra.json"
extra = json.loads(ep.read_text()) if ep.exists() else {}
extra["assay"] = out
ep.write_text(json.dumps(extra, indent=1))
print("\n".join(lines))
