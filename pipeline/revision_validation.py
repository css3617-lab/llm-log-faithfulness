"""Revision: validity of the audit on the adjudicated sample (seed-1 summaries, original prompts)."""
import json, math
import pandas as pd
import sys
sys.path.insert(0, "pipeline")
import revision_ind as RI  # noqa: E402

L = json.load(open("results_rev/adjudication_labels.json"))
ev = pd.DataFrame(json.load(open("results_rev/adjudication_items.json")))
ev["label"] = ev.key.map(lambda k: L[k][0]); ev["reason"] = ev.key.map(lambda k: L[k][1])
I = pd.read_csv("results_rev/indicators.csv", low_memory=False)
I = I[(I.set == "runs") & (I.run == 1)]
I["skey"] = I.model + "|" + I.prompt + "|" + I.id
ev["skey"] = ev.model + "|" + ev.prompt + "|" + ev.id
ev["indicator"] = ev.raw_form.map(RI.NORMS["full"])
cur = I.set_index(["skey", "indicator"])[["sup_full", "sup_ref"]]
cur = cur[~cur.index.duplicated()]
ev = ev.join(cur.rename(columns={"sup_full": "now_full", "sup_ref": "now_ref"}), on=["skey", "indicator"])
ev["now_full"] = ev.now_full.fillna(ev.sup_full).astype(int); ev["now_ref"] = ev.now_ref.fillna(ev.sup_ref).astype(int)
ev["truth_unsup"] = ev.label.isin(["FAB", "NEAR"]).astype(int)
ev["adjudicator"] = "AI-assisted (Claude, Anthropic), written criteria, evidence line per item; not yet checked by a second rater"
ev[["key", "stratum", "model", "prompt", "id", "type", "raw_form", "indicator", "now_full", "now_ref", "in_raw", "label", "reason",
    "evidence", "context", "adjudicator"]].rename(columns={"now_full": "primary_supported", "now_ref": "reference_supported"}).to_csv(
    "results_rev/adjudication.csv", index=False)


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


out = {}
for st in ("D", "F", "S", "R-alias", "R-ellipsis"):
    for m in sorted(ev.model.unique()):
        g = ev[(ev.stratum == st) & (ev.model == m)]
        if len(g):
            out[f"{st}|{m}"] = g.label.value_counts().to_dict()
# flag precision: share of flagged indicators (primary unsupported) that are truly unsupported, NONCLAIM counted apart
F = ev[ev.stratum == "F"]
for m, g in F.groupby("model"):
    g2 = g[g.now_full == 0]
    k = int(g2.truth_unsup.sum()); n = len(g2)
    out[f"flag_precision|{m}"] = {"true_unsupported": k, "flagged": n, "share": k / n, "ci": wilson(k, n),
                                  "nonclaim": int((g2.label == "NONCLAIM").sum()),
                                  "false_alarm_sup": int((g2.label == "SUP").sum())}
S = ev[ev.stratum == "S"]
out["false_support_in_S"] = {"k": int(S.truth_unsup.sum()), "n": len(S), "ci": wilson(int(S.truth_unsup.sum()), len(S))}
D = ev[ev.stratum == "D"]
out["disagreements"] = {"n": len(D), "truly_unsupported": int(D.truth_unsup.sum()), "reference_correct": int(D.truth_unsup.sum()),
                        "primary_correct": int((1 - D.truth_unsup).sum())}
R = ev[ev.stratum.str.startswith("R")]
out["rule_cleared"] = {"n": len(R), "equivalent": int((R.label == "SUP").sum()), "ci": wilson(int((R.label == "SUP").sum()), len(R))}
# corrected EHR per model: flagged x precision + disagreement cases + both-supported x false-support rate
for m in sorted(I.model.unique()):
    im = I[I.model == m]
    n = len(im); flagged = int((im.sup_full == 0).sum()); both = int(((im.sup_full == 1) & (im.sup_ref == 1)).sum())
    dis = D[D.model == m]; fp = out[f"flag_precision|{m}"]["share"]
    corrected = (flagged * fp + dis.truth_unsup.sum() * (int(((im.sup_full == 1) & (im.sup_ref == 0)).sum()) / max(1, len(dis)))) / n
    out[f"EHR|{m}"] = {"indicators": n, "primary_EHR": flagged / n, "reference_EHR": int((im.sup_ref == 0).sum()) / n,
                       "adjudication_corrected_EHR": corrected}
# agreement primary vs reference over all seed-1 indicators
a = pd.crosstab(I.sup_full, I.sup_ref)
po = (a.loc[0, 0] + a.loc[1, 1]) / a.values.sum()
pe = ((a.loc[0].sum() * a[0].sum()) + (a.loc[1].sum() * a[1].sum())) / a.values.sum() ** 2
out["primary_vs_reference"] = {"table": {f"{i}{j}": int(a.loc[i, j]) if (i in a.index and j in a.columns) else 0
                                         for i in (0, 1) for j in (0, 1)}, "agreement": po, "kappa": (po - pe) / (1 - pe)}
json.dump(out, open("results_rev/validation.json", "w"), indent=1, default=float)
for k, v in out.items():
    print(k, v)
