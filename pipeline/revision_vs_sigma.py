"""Paired comparison of each model/prompt (technique level) against the strict Sigma baseline:
exact McNemar on hits, paired bootstrap on micro F1 difference. -> results_rev/neutral_vs_sigma.csv"""
import json, re, sys, random
import pandas as pd
from scipy.stats import binomtest
sys.path.insert(0, "pipeline")
import metrics as M  # noqa: E402
scen = M.load_bench("bench"); det = json.load(open("baselines/sigma_detections.json"))
cit = set(json.load(open("results_rev/sigma_rules_citing_otrf.json")))
strict = lambda x: x.get("level") in ("medium", "high", "critical") and "detection.threat-hunting" not in (x.get("tags") or [])
def tags(ds):
    out = set()
    for x in ds:
        for t in x.get("tags") or []:
            m = re.fullmatch(r"attack\.t(\d{4})(?:\.(\d{3}))?", t)
            if m: out.add("T" + m.group(1))
    return out
sig = {}
for s in scen:
    p = tags([x for d in s["dirs"] for x in det.get(d, []) if strict(x) and (x.get("id") or x.get("rule_id")) not in cit])
    g = M.parents(set(s["techniques"])); tp = len(p & g); sig[s["id"]] = (tp, len(p) - tp, len(g) - tp)
S = pd.read_csv("results_rev/summaries.csv")
main = S[((S.set.isin(["runs", "runs_api"])) & (S.prompt == "P0")) | (S.set.isin(["runs_rev", "runs_api"]) & S.prompt.str.endswith("n"))]
main = main[main.run == 1]
def f1(rows):
    TP = sum(r[0] for r in rows); FP = sum(r[1] for r in rows); FN = sum(r[2] for r in rows)
    p = TP / (TP + FP) if TP + FP else 0; r = TP / (TP + FN) if TP + FN else 0
    return 2 * p * r / (p + r) if p + r else 0
out = []
for (m, pr), g in main.groupby(["model", "prompt"]):
    g = g.drop_duplicates("id").set_index("id")
    ids = [i for i in sig if i in g.index]
    A = [(int(g.loc[i, "tech_tp"]), int(g.loc[i, "tech_fp"]), int(g.loc[i, "tech_fn"])) for i in ids]; B = [sig[i] for i in ids]
    ha = [a[0] > 0 for a in A]; hb = [b[0] > 0 for b in B]
    b01 = sum(1 for x, y in zip(ha, hb) if x and not y); b10 = sum(1 for x, y in zip(ha, hb) if y and not x)
    p = binomtest(b01, b01 + b10, 0.5).pvalue if b01 + b10 else 1.0
    rnd = random.Random(11); d = []
    for _ in range(2000):
        k = [rnd.randrange(len(ids)) for _ in ids]; d.append(f1([A[j] for j in k]) - f1([B[j] for j in k]))
    d.sort()
    out.append({"model": m, "prompt": pr, "n": len(ids), "hit_model": sum(ha) / len(ids), "hit_sigma": sum(hb) / len(ids), "p_hit": p,
                "F1_model": f1(A), "F1_sigma": f1(B), "dF1": f1(A) - f1(B), "dF1_lo": d[50], "dF1_hi": d[1949]})
pd.DataFrame(out).to_csv("results_rev/neutral_vs_sigma.csv", index=False)
print(pd.DataFrame(out).round(3).to_string())
