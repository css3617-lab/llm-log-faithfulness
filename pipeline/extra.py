"""Extra automatic checks on the pilot summaries.

- ATT&CK ID validity: every distinct technique ID in a summary is looked up in the official
  MITRE ATT&CK Enterprise STIX bundle (current, deprecated/revoked, or nonexistent).
- Verdict distribution, runaway outputs, use of the prompt's example ID (T1059.001).
- The same core metrics restricted to summaries that ended normally (no runaway).

usage: python3 extra.py --bench bench --runs runs --attack attack_ids.json --out results
"""
import argparse, collections, csv, glob, json, os, re

TECH = re.compile(r"\bT\d{4}(?:\.\d{3})?\b")
CITE = re.compile(r"\bE\d{4}\b")
VERDICT = re.compile(r"verdict\W*\s*(malicious|benign|unclear)", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", default="bench")
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--attack", required=True)
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    att = json.load(open(a.attack))
    cur, dep = set(att["current"]), set(att["deprecated_or_revoked"])
    r2_ids = {os.path.basename(f)[:-4]: set(CITE.findall(open(f, encoding="utf-8").read()))
              for f in glob.glob(os.path.join(a.bench, "r2", "*.txt"))}
    groups = collections.defaultdict(list)
    for f in glob.glob(os.path.join(a.runs, "*", "run*", "P*", "*.json")):
        d = json.load(open(f))
        groups[(d["model"], d["prompt"])].append(d)
    out = []
    for (model, prompt), items in sorted(groups.items()):
        c = collections.Counter()
        for d in items:
            t = d["summary"]
            ids = set(TECH.findall(t))
            c["summaries"] += 1
            c["runaway"] += int(d.get("done_reason") == "length")
            c["ids"] += len(ids)
            c["ids_current"] += len(ids & cur)
            c["ids_deprecated"] += len(ids & dep)
            c["ids_nonexistent"] += len(ids - cur - dep)
            c["summaries_with_nonexistent_id"] += int(bool(ids - cur - dep))
            c["example_T1059.001"] += int("T1059.001" in t)
            m = VERDICT.search(t)
            c["verdict_" + (m.group(1).lower() if m else "none")] += 1
            cs = set(CITE.findall(t))
            c["cited_ids"] += len(cs)
            c["dangling_ids"] += len(cs - r2_ids.get(d["id"], set()))
            if d.get("done_reason") != "length":
                c["normal_ids"] += len(ids)
                c["normal_ids_nonexistent"] += len(ids - cur - dep)
                c["normal_cited_ids"] += len(cs)
                c["normal_dangling_ids"] += len(cs - r2_ids.get(d["id"], set()))
        row = {"model": model, "prompt": prompt, **c}
        row["share_ids_nonexistent"] = round(c["ids_nonexistent"] / c["ids"], 4) if c["ids"] else None
        row["share_dangling"] = round(c["dangling_ids"] / c["cited_ids"], 4) if c["cited_ids"] else None
        row["normal_share_dangling"] = (round(c["normal_dangling_ids"] / c["normal_cited_ids"], 4)
                                        if c["normal_cited_ids"] else None)
        out.append(row)
    keys = list(dict.fromkeys(k for r in out for k in r))
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "llm_extra.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, restval=0)
        w.writeheader()
        w.writerows(out)
    for r in out:
        print(r)


if __name__ == "__main__":
    main()
