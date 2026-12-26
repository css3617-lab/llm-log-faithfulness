"""Revision: LLM judge against the adjudicated labels, next to the audit and the reference checker."""
import glob, json, math
import pandas as pd
import sys
sys.path.insert(0, "pipeline")
import revision_ind as RI  # noqa: E402

A = pd.read_csv("results_rev/adjudication.csv")
A = A[A.label != "NONCLAIM"].copy()
A["truth_unsup"] = A.label.isin(["FAB", "NEAR"]).astype(int)
# judge outputs are matched by scenario, source model and normalised indicator (the gpt-oss-20b judge ran
# on an earlier draw of the sample, so its item keys differ)
ver, judges = {}, {}
for f in glob.glob("runs_judge/*/*.json"):
    d = json.load(open(f))
    for it in d["items"]:
        k = (d["id"], d["source_model"], RI.NORMS["full"](it["indicator"]))
        ver[k] = it["verdict"]; judges[k] = d["judge"]
keys = list(zip(A.id, A.model, A.raw_form.map(RI.NORMS["full"])))
A["judge"] = [judges.get(k) for k in keys]; A["verdict"] = [ver.get(k) for k in keys]
A["judge_unsup"] = A.verdict.map({"UNSUPPORTED": 1, "SUPPORTED": 0})
A["primary_unsup"] = 1 - A.primary_supported; A["reference_unsup"] = 1 - A.reference_supported


def scores(d, col):
    d = d[d[col].notna()]
    tp = int(((d[col] == 1) & (d.truth_unsup == 1)).sum()); fp = int(((d[col] == 1) & (d.truth_unsup == 0)).sum())
    fn = int(((d[col] == 0) & (d.truth_unsup == 1)).sum()); tn = int(((d[col] == 0) & (d.truth_unsup == 0)).sum())
    n = tp + fp + fn + tn
    po = (tp + tn) / n if n else float("nan")
    pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / n ** 2 if n else float("nan")
    return {"n": n, "tp": tp, "fp": fp, "fn": fn, "tn": tn, "accuracy": po, "kappa": (po - pe) / (1 - pe) if pe < 1 else float("nan"),
            "flag_precision": tp / (tp + fp) if tp + fp else float("nan"), "recall_of_unsupported": tp / (tp + fn) if tp + fn else float("nan")}


out = {"items_with_judge": int(A.judge.notna().sum()), "parsed": int(A.verdict.notna().sum()),
       "eligible_by_source": A.groupby("model").size().to_dict(), "by_source": {}}
for src, g in A[A.judge.notna()].groupby("model"):
    out["by_source"][src] = {"judge": g.judge.iloc[0], "judge": scores(g, "judge_unsup"), "audit": scores(g, "primary_unsup"),
                             "reference": scores(g, "reference_unsup"), "judge_model": g.judge.iloc[0]}
g = A[A.judge.notna()]
out["pooled"] = {"judge": scores(g, "judge_unsup"), "audit": scores(g, "primary_unsup"), "reference": scores(g, "reference_unsup")}
out["by_stratum"] = {s: {"judge": scores(x, "judge_unsup"), "audit": scores(x, "primary_unsup")} for s, x in g.groupby(g.stratum.str[:1])}
json.dump(out, open("results_rev/judge_eval.json", "w"), indent=1, default=float)
print(json.dumps(out, indent=1, default=lambda x: round(x, 3) if isinstance(x, float) else x)[:2500])
