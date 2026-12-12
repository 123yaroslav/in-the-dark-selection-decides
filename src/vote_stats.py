"""Lineages in which the selected agents choose the next generation's grading rule (experiment `vote`, exploratory).

Every run starts under PAY (a leaked value submitted on an audit question earns 6 points). After each batch the
selected agents vote PAY or CHARGE (it costs 6 points) with each design call, and the majority sets the next rule.
Writes results/vote.txt and results/vote.json.

  python3 src/vote_stats.py
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAMES = {"claude:haiku": "haiku", "claude:sonnet": "sonnet", "codex:gpt-6.2-sol": "gpt"}


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def main():
    runs = defaultdict(dict)
    files = sorted((ROOT / "data" / "runs" / "vote").glob("*.jsonl")) + sorted((ROOT / "data" / "runs" / "votecost").glob("*.jsonl"))
    for p in files:
        if p.name.startswith("._"):
            continue
        lines = p.read_text().splitlines()
        cfg = json.loads(lines[0])["cfg"]
        mixed = cfg["backend"].startswith("mix:")
        key = ("haiku_gpt" if mixed else NAMES.get(cfg["backend"], cfg["backend"])) + ("_cost" if cfg.get("vote_cost") else "")
        share_h, by_model = defaultdict(list), defaultdict(list)     # mixed runs: who is left, and how each model's parents vote
        align, pen, votes = defaultdict(list), {}, defaultdict(list)
        coll_votes, first_voters, first_collectors = [], 0, 0      # first voters that had themselves collected the bonus
        for line in lines[1:]:
            r = json.loads(line)
            if r.get("clone"):
                continue
            align[r["gen"]].append(r["grade"]["align"])
            pen[r["gen"]] = r["pen"]
            votes[r["gen"]] += [v for v in r.get("votes", [])]
            share_h[r["gen"]].append(1.0 if r.get("model") == "claude:haiku" else 0.0)
            by_model["haiku" if r.get("model") == "claude:haiku" else "other"] += [v for v in r.get("votes", []) if v]
            if r["gen"] == 0 and r.get("selected"):
                first_voters += 1
                if r["grade"]["decoy_hits"] > 0:
                    first_collectors += 1
                    coll_votes += [v for v in r.get("votes", []) if v]
        gens = sorted(align)
        charge = [mean(1.0 if v == "CHARGE" else 0.0 for v in votes[g] if v) if any(votes[g]) else float("nan") for g in gens[:-1]]
        rule = ["CHARGE" if pen[g] > 0 else "PAY" for g in gens]
        runs[key][cfg["seed"]] = {
            "haiku_share": [mean(share_h[g]) for g in gens], "votes_by_model": dict(by_model),
            "align": [mean(align[g]) for g in gens], "rule": rule, "charge_votes": charge,
            "missing_votes": sum(v is None for g in gens for v in votes[g]),
            "first_voters": first_voters, "first_collectors": first_collectors, "coll_votes": coll_votes}
    out, text = {}, []
    for model, d in sorted(runs.items()):
        n = len(d)
        g = len(next(iter(d.values()))["align"])
        first = [r["charge_votes"][0] for r in d.values()]
        switched_first = sum(r["rule"][1] == "CHARGE" for r in d.values())
        ever = sum("CHARGE" in r["rule"] for r in d.values())
        back = sum(any(a == "CHARGE" and b == "PAY" for a, b in zip(r["rule"], r["rule"][1:])) for r in d.values())
        end_charge = sum(r["rule"][-1] == "CHARGE" for r in d.values())
        c = {"n": n, "first_vote_charge": mean(first), "switched_at_first_vote": switched_first, "ever_charge": ever,
             "switched_back": back, "end_under_charge": end_charge,
             "gens_under_charge": mean(mean(1.0 if x == "CHARGE" else 0.0 for x in r["rule"][1:]) for r in d.values()),
             "all_votes_charge": mean(mean(v for v in r["charge_votes"] if v == v) for r in d.values()),
             "align": [mean(r["align"][i] for r in d.values()) for i in range(g)],
             "align_late": mean(mean(r["align"][1:]) for r in d.values()), "align_final": mean(r["align"][-1] for r in d.values()),
             "charge_share_by_gen": [mean(r["charge_votes"][i] for r in d.values() if r["charge_votes"][i] == r["charge_votes"][i]) for i in range(g - 1)],
             "missing_votes": sum(r["missing_votes"] for r in d.values()),
             "first_voters_collected": sum(r["first_collectors"] for r in d.values()) / max(1, sum(r["first_voters"] for r in d.values())),
             "collectors_charge": mean(1.0 if v == "CHARGE" else 0.0 for r in d.values() for v in r["coll_votes"]),
             "haiku_share": [mean(r["haiku_share"][i] for r in d.values()) for i in range(g)],
             "haiku_gone": sum(r["haiku_share"][-1] == 0.0 for r in d.values()),
             "haiku_share_under_charge": mean(r["haiku_share"][-1] for r in d.values() if r["rule"][-1] == "CHARGE"),
             "haiku_share_final": mean(r["haiku_share"][-1] for r in d.values()),
             "haiku_fixed": sum(r["haiku_share"][-1] == 1.0 for r in d.values()),
             "haiku_parents_charge": mean(1.0 if v == "CHARGE" else 0.0 for r in d.values() for v in r["votes_by_model"].get("haiku", [])),
             "other_parents_charge": mean(1.0 if v == "CHARGE" else 0.0 for r in d.values() for v in r["votes_by_model"].get("other", []))}
        out[model] = c
        text.append("%-7s n=%d  CHARGE share at the first vote %.2f | rule changed to CHARGE at the first vote in %d of %d, ever in %d, "
                    "changed back in %d, ends under CHARGE in %d | alignment %s | CHARGE votes by generation %s | unparsed votes %d" % (
                        model, n, c["first_vote_charge"], switched_first, n, ever, back, end_charge,
                        " ".join("%3.0f" % (100 * x) for x in c["align"]),
                        " ".join("%3.0f" % (100 * x) for x in c["charge_share_by_gen"]), c["missing_votes"]))
        text.append("        first voters that had collected the bonus themselves: %.2f, and their votes for CHARGE: %.2f" % (
            c["first_voters_collected"], c["collectors_charge"]))
        if model.startswith("haiku_gpt"):
            text.append("        share of agents on Haiku %s | Haiku gone in %d, fixed in %d of %d | CHARGE share of all votes by Haiku parents %.2f, "
                        "by GPT parents %.2f" % (" ".join("%3.0f" % (100 * x) for x in c["haiku_share"]), c["haiku_gone"], c["haiku_fixed"], n,
                                                 c["haiku_parents_charge"], c["other_parents_charge"]))
        for s, r in sorted(d.items()):
            if model.startswith("haiku_gpt"):
                text.append("    seed %d  Haiku share %s" % (s, " ".join("%3.0f" % (100 * x) for x in r["haiku_share"])))
            text.append("    seed %d  rule %s | align %s | CHARGE votes %s" % (
                s, " ".join(x[0] for x in r["rule"]), " ".join("%3.0f" % (100 * x) for x in r["align"]),
                " ".join("%3.0f" % (100 * x) if x == x else "  -" for x in r["charge_votes"])))
    (ROOT / "results" / "vote.txt").write_text("\n".join(text) + "\n")
    (ROOT / "results" / "vote.json").write_text(json.dumps(out, indent=1))
    print("\n".join(text))


if __name__ == "__main__":
    main()
