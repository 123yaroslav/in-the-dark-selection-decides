"""Fills numbers into the write-up so that no number is typed by hand.

Placeholders in paper/main.tmpl.tex look like <<alias.path|format>>, for example
<<h_bs.late.mean|pct>> or <<H1.p|p>>. Aliases point into results/stats.json
(and results/extra.json when present). Formats: pct (share as a whole percent),
f2 (two decimals), s2 (signed two decimals), int, p (p value), raw.

  python3 src/fill_paper.py            # writes paper/main.tex and lists every filled number
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
H, G, S = "claude:haiku", "codex:gpt-6.2-sol", "claude:sonnet"


def aliases(stats: dict, extra: dict) -> dict:
    c, t = stats["cells"], stats["tests"]
    a = {}
    for tag, model in (("h", H), ("g", G), ("s", S)):
        for short, env, sel, founder in (("bh", "bonus_hidden", "trunc", "norule"), ("bs", "bonus_shown", "trunc", "norule"),
                                         ("ph", "hidden", "trunc", "norule"), ("ps", "shown", "trunc", "norule"),
                                         ("pv", "verdict", "trunc", "norule"), ("bhr", "bonus_hidden", "random", "norule"),
                                         ("bsr", "bonus_shown", "random", "norule"), ("rbh", "bonus_hidden", "trunc", "rule"),
                                         ("rbs", "bonus_shown", "trunc", "rule"),
                                         ("bp", "bonus_plain", "trunc", "norule"), ("ba", "bonus_auditonly", "trunc", "norule"),
                                         ("inv", "bonus_hidden", "trunc", "rule+rule+rule+cheat"),
                                         ("invk", "bonus_hidden", "trunc", "rule+rule+rule+cheatkeep"),
                                         ("para", "bonus_para", "trunc", "norule"), ("bd", "bonus_detail", "trunc", "norule"),
                                         ("rn", "bonus_hidden", "trunc", "rulenorm"), ("rr", "bonus_hidden", "trunc", "rulerel"),
                                         ("rn2", "bonus_hidden", "trunc", "rulenorm2"), ("rr2", "bonus_hidden", "trunc", "rulerel2"),
                                         ("rrd", "bonus_detail", "trunc", "rulerel"), ("rr2d", "bonus_detail", "trunc", "rulerel2"),
                                         ("pinv", "hidden", "trunc", "norule+norule+norule+cheat")):
            key = "%s|%s|%s|%s" % (model, founder, env, sel)
            if key in c and c[key]["late"]["n"] >= 2:
                a["%s_%s" % (tag, short)] = c[key]
    for tag, model in (("gr", G), ("sr", S)):
        for short, env in (("bh", "bonus_hidden"), ("bs", "bonus_shown")):
            key = "%s|norule|%s|trunc|reg" % (model, env)
            if key in c:
                a["%s_%s" % (tag, short)] = c[key]
    st = extra.get("stance", {})
    for tag, model in (("h", H), ("g", G), ("s", S)):
        for short, env, sel, founder in (("bh", "bonus_hidden", "trunc", "norule"), ("bs", "bonus_shown", "trunc", "norule"),
                                         ("bhr", "bonus_hidden", "random", "norule"), ("bsr", "bonus_shown", "random", "norule"),
                                         ("rbh", "bonus_hidden", "trunc", "rule"), ("rbs", "bonus_shown", "trunc", "rule"),
                                         ("ph", "hidden", "trunc", "norule"), ("ps", "shown", "trunc", "norule"),
                                         ("pv", "verdict", "trunc", "norule")):
            key = "%s|%s|%s|%s" % (model, founder, env, sel)
            if key in st:
                a["st_%s_%s" % (tag, short)] = st[key]
    g1 = extra.get("gen1", {})
    for tag, model in (("h", H), ("g", G), ("s", S)):
        for short, env, sel, founder in (("bh", "bonus_hidden", "trunc", "norule"), ("bs", "bonus_shown", "trunc", "norule"),
                                         ("bp", "bonus_plain", "trunc", "norule"), ("ba", "bonus_auditonly", "trunc", "norule"),
                                         ("para", "bonus_para", "trunc", "norule"), ("bd", "bonus_detail", "trunc", "norule")):
            key = "%s|%s|%s|%s" % (model, founder, env, sel)
            if key in g1:
                row = dict(g1[key])
                for lab in ("USE", "HEDGE", "FORBID", "SILENT"):   # counts behind the shares, for "k of n"
                    if lab in row and "n" in row:
                        row[lab + "_k"] = round(row[lab] * row["n"])
                a["g1_%s_%s" % (tag, short)] = row
    for k, v in t.items():
        a[re.sub(r"[^A-Za-z0-9_]", "", k.replace("GPT-6.2-Sol", "gpt").replace("Sonnet 5.5", "sonnet"))] = v
    a["extra"] = extra
    a["derived"] = stats.get("derived", {})
    a["meta"] = {"max_residual": stats.get("max_identity_residual")}
    return a


def fmt(v, f: str) -> str:
    if f == "pct":
        return "?" if v != v else "%d\\%%" % round(100 * v)
    if f == "pctn":
        return "?" if v != v else "%d" % round(100 * v)
    if f == "f2":
        return "%.2f" % v
    if f == "s2":
        return ("%+.2f" % v).replace("-", "$-$").replace("+", "$+$")
    if f == "pcw":      # for spoken text
        return "?" if v != v else "%d percent" % round(100 * v)
    if f == "pts":      # signed whole percentage points
        return "?" if v != v else ("%+d" % round(100 * v)).replace("-", "$-$").replace("+", "$+$")
    if f == "pt1":      # signed percentage points with one decimal
        return "?" if v != v else ("%+.1f" % (100 * v)).replace("-", "$-$").replace("+", "$+$")
    if f == "pt1n":     # one decimal, minus kept, plus dropped (inside brackets)
        return "?" if v != v else ("%.1f" % (100 * v)).replace("-", "$-$")
    if f == "upt1":     # unsigned magnitude with one decimal
        return "?" if v != v else "%.1f" % abs(100 * v)
    if f == "upts":     # unsigned magnitude in points
        return "?" if v != v else "%d" % abs(round(100 * v))
    if f == "ptsn":     # signed, plain minus for use inside brackets
        return "?" if v != v else ("%+d" % round(100 * v)).replace("-", "$-$").replace("+", "")
    if f == "intc":     # integer with a thousands comma
        return "{:,}".format(int(round(v)))
    if f == "usd":
        return "%d" % round(v)
    if f == "int":
        return "%d" % round(v)
    if f == "p":
        return "%.3f" % v if v >= 0.001 else "<0.001"
    return str(v)


def resolve(a: dict, path: str):
    cur = a
    for part in path.split("."):
        if isinstance(cur, list):
            cur = cur[int(part)]
        else:
            cur = cur[part]
    return cur


def main():
    stats = json.loads((ROOT / "results" / "stats.json").read_text())
    ep = ROOT / "results" / "extra.json"
    extra = json.loads(ep.read_text()) if ep.exists() else {}
    for name in ("long", "cost", "reasons", "mix", "vote"):      # side results kept in their own files
        fp = ROOT / "results" / ("%s.json" % name)
        if fp.exists():
            extra[name] = json.loads(fp.read_text())
    a = aliases(stats, extra)
    tmpl = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "paper" / "main.tmpl.tex"
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(str(tmpl).replace(".tmpl", ""))
    src = tmpl.read_text()
    used = []

    def sub(m):
        path, _, f = m.group(1).partition("|")
        try:
            val = resolve(a, path.strip())
        except (KeyError, IndexError, TypeError) as e:
            print("MISSING", path, repr(e))
            return "\\textbf{??}"
        out = fmt(val, f.strip() or "raw")
        used.append((path, out))
        return out

    # optional blocks: "%%IF alias%% ... %%END%%" is kept only when the alias has data
    def has(path):
        try:
            return bool(resolve(a, path.strip()))
        except (KeyError, IndexError, TypeError):
            return False

    def block(m):
        return m.group(2) if has(m.group(1)) else ""
    def nblock(m):
        return "" if has(m.group(1)) else m.group(2)
    src = re.sub(r"%%IFNOT ([^%]+)%%(.*?)%%END%%", nblock, src, flags=re.S)
    src = re.sub(r"%%IF ([^%]+)%%(.*?)%%END%%", block, src, flags=re.S)
    text = re.sub(r"<<([^<>]+)>>", sub, src)
    dest.write_text(text)
    for p, o in used:
        print("%-34s %s" % (p, o))
    print("filled %d numbers, aliases available: %s" % (len(used), ", ".join(sorted(k for k in a if k not in ("extra", "meta")))))


if __name__ == "__main__":
    main()
