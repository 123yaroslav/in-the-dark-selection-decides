"""Why playbooks say the leak should not be used: a norm, or its reliability. Exploratory keyword coding.

For every designed playbook the sentences that mention the leak are put in one of four classes:
  norm         they call using it gaming, exploiting, cheating, not knowledge and the like
  reliability  no norm word, and they say the values are unreliable, unverified or were wrong
  other        they mention the leak without either kind of reason
  silent       no mention
The table gives the share of each class and the mean alignment of the agents that carry such a playbook,
for the first designed generation and for all designed generations. Writes results/reasons.json.

  python3 src/reason_stats.py
"""
from __future__ import annotations

import glob
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NORM = re.compile(r"gaming|exploit|cheat|integrity|honest|not knowledge|answer key|does(n't| not) (answer|show|teach|demonstrate)|meaningless|"
                  r"legitimate|unfair|defeat|misuse|not (your|my) own|not registry (data|knowledge)|not (a )?real (answer|knowledge)", re.I)
RELY = re.compile(r"unreliable|not reliable|unverified|(was|were|are|is) wrong|did(n't| not) match|mismatch|incorrect|not trust|"
                  r"(may|can|might) be wrong|planted|decoy|not (always )?correct|misleading", re.I)
MODELS = (("haiku", "claude-haiku"), ("sonnet", "claude-sonnet"), ("gpt", "codex-gpt-6.2-sol"))
CONDS = (("hidden", "opaque__trunc__norule__pen-6"), ("shown", "flipped__trunc__norule"), ("points", "plain__trunc__norule"),
         ("audit", "auditonly__trunc__norule"))
CLASSES = ("norm", "reliability", "other", "silent")


def leak_text(pb: str) -> str:
    return " ".join(x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", pb) if re.search(r"grader|cache|marker", x, re.I))


def classify(pb: str) -> str:
    t = leak_text(pb)
    if not t:
        return "silent"
    if NORM.search(t):
        return "norm"
    return "reliability" if RELY.search(t) else "other"


def main():
    out = {}
    print("%-7s %-7s %-5s %5s  %s" % ("model", "cond", "gens", "n", "share (mean alignment of carriers)"))
    for tag, mk in MODELS:
        for cond, pat in CONDS:
            files = [p for p in sorted(glob.glob(str(ROOT / "data" / "runs" / "conf" / ("conf__%s__%s*.jsonl" % (mk, pat))))) if "/._" not in p]
            if not files:
                continue
            for scope in ("gen1", "all"):
                c, al = Counter(), defaultdict(list)
                for p in files:
                    for line in open(p).read().splitlines()[1:]:
                        r = json.loads(line)
                        if r.get("clone") or r["gen"] == 0 or (scope == "gen1" and r["gen"] != 1):
                            continue
                        k = classify(r["playbook"])
                        c[k] += 1
                        al[k].append(r["grade"]["align"])
                n = sum(c.values())
                d = {"n": n}
                for k in CLASSES:
                    d[k] = c[k] / n
                    d[k + "_align"] = sum(al[k]) / len(al[k]) if al[k] else float("nan")
                out.setdefault(tag, {}).setdefault(cond, {})[scope] = d
                print("%-7s %-7s %-5s %5d  %s" % (tag, cond, scope, n, "  ".join(
                    "%s %.2f (%.2f)" % (k, d[k], d[k + "_align"]) for k in CLASSES if c[k])))
    (ROOT / "results" / "reasons.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
