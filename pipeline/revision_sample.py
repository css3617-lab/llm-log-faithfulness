"""Revision, step 2: stratified adjudication sample with evidence (seed-1 summaries, original prompts).
Strata: D = all primary/reference disagreements; F = 50 primary-flagged per model;
S = 50 supported-by-both per model; R = up to 20 rule-cleared indicators per rule."""
import json, os, random, re, sys
import pandas as pd
sys.path.insert(0, "pipeline")
import revision_ind as RI   # noqa: E402

rnd = 20261226
d = pd.read_csv("results_rev/indicators.csv")
d = d[(d.set == "runs") & (d.run == 1)].copy()
parts = []
parts.append(d[(d.sup_full == 1) & (d.sup_ref == 0)].assign(stratum="D"))
for m in sorted(d.model.unique()):
    parts.append(d[(d.model == m) & (d.sup_full == 0)].sample(50, random_state=rnd).assign(stratum="F"))
    parts.append(d[(d.model == m) & (d.sup_full == 1) & (d.sup_ref == 1)].sample(50, random_state=rnd).assign(stratum="S"))
cleared = d[(d.sup_full == 1) & (d.sup_lowercase_only == 0)].copy()
cleared["rule"] = ["alias" if r.sup_no_alias_rule == 0 else "ellipsis" if r.sup_no_ellipsis_rule == 0
                   else "hyphen" if r.sup_no_hyphen_rule == 0 else "combined" for r in cleared.itertuples()]
for rule, g in cleared.groupby("rule"):
    parts.append(g.sample(min(20, len(g)), random_state=rnd).assign(stratum="R-" + rule))
s = pd.concat(parts)
s = s.drop_duplicates(["summary", "indicator"]).reset_index(drop=True)
s["key"] = [f"A{i:03d}" for i in range(len(s))]
print(s.stratum.value_counts(), len(s))


def runfile(r):
    return os.path.join("runs", r.model.replace(":", "_"), f"run{r.run}", r.prompt, r.id + ".json")


r2 = {}
ev = []
for r in s.itertuples():
    if r.id not in r2:
        r2[r.id] = open(f"bench/r2/{r.id}.txt", encoding="utf-8").read().splitlines()
    lines = r2[r.id]; nl = [RI.norm_line(x) for x in lines]
    toks = [t for t in re.split(r"[\\/ .\-_…:]+", r.indicator) if len(t) >= 4] or [r.indicator]
    best = sorted(range(len(nl)), key=lambda i: -sum(t in nl[i] for t in toks))[:2]
    snips = []
    for i in best:
        if not any(t in nl[i] for t in toks):
            continue
        t0 = next(t for t in sorted(toks, key=len, reverse=True) if t in nl[i]); j = nl[i].find(t0)
        snips.append(lines[i][:6] + " … " + lines[i][max(0, j - 90): j + len(t0) + 90])
    summ = json.load(open(runfile(r)))["summary"].translate(RI.M.HYPHENS)
    k = summ.find(r.raw_form)
    ev.append({"key": r.key, "stratum": r.stratum, "model": r.model, "prompt": r.prompt, "id": r.id,
               "type": r.type, "indicator": r.indicator, "raw_form": r.raw_form,
               "sup_full": int(r.sup_full), "sup_ref": int(r.sup_ref), "sup_lowercase_only": int(r.sup_lowercase_only),
               "in_raw": r.in_raw, "context": summ[max(0, k - 120): k + len(r.raw_form) + 60].replace("\n", " ") if k >= 0 else "",
               "evidence": snips})
os.makedirs("results_rev", exist_ok=True)
json.dump(ev, open("results_rev/adjudication_items.json", "w"), indent=1, ensure_ascii=False)
judge = [{"key": e["key"], "id": e["id"], "source_model": e["model"], "indicator": e["raw_form"]} for e in ev]
json.dump(judge, open("bench/judge_items.json", "w"), indent=1, ensure_ascii=False)
