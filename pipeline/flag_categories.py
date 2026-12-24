"""Classify every unsupported indicator into three exclusive categories:

raw_only  - the string occurs in the raw logs but not in the rendering the model saw
composed  - every path component (>= 3 characters, drive letters dropped) occurs in ONE line of the
            normalised rendering, so the model joined fields of a single event (a registry key and a value
            name, or a directory and a child path) instead of copying an existing string
other     - neither: a wrong location, a wrong hive, a misspelt or invented artefact

usage: python3 -I pipeline/flag_categories.py results_cs/flagged_indicators.csv bench results_cs/flag_categories.csv
"""
import collections, csv, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metrics as M  # noqa: E402


def components(v):
    parts = [p for p in v.replace("/", "\\").split("\\") if p]
    return [p for p in parts if len(p) >= 3 and not (len(p) == 2 and p.endswith(":"))]


def main(flag_csv, bench, out_csv):
    lines_cache = {}
    counts = collections.defaultdict(collections.Counter)
    detail = []
    for r in csv.DictReader(open(flag_csv)):
        if r["run"] != "1":
            continue
        sid = r["id"]
        if sid not in lines_cache:
            txt = open(os.path.join(bench, "r2", sid + ".txt"), encoding="utf-8").read()
            lines_cache[sid] = [M.norm(l) for l in txt.splitlines()]
        v = r["indicator"]
        comps = components(v)
        if r["in_raw_logs"] == "1":
            cat = "raw_only"
        elif len(comps) >= 2 and any(all(c in l for c in comps) for l in lines_cache[sid]):
            cat = "composed"
        else:
            cat = "other"
        counts[(r["model"], r["prompt"])][cat] += 1
        detail.append({**r, "category": cat})
    rows = [{"model": m, "prompt": p, "unsupported": sum(c.values()), "raw_only": c["raw_only"],
             "composed": c["composed"], "other": c["other"]} for (m, p), c in sorted(counts.items())]
    with open(out_csv, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with open(out_csv.replace(".csv", "_detail.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(detail[0])); w.writeheader(); w.writerows(detail)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main(*sys.argv[1:4])
