"""Design-weighted accuracy of the audit, the reference checker and the LLM judges.
The adjudicated sample is stratified: every audit/reference disagreement (census), 50 flagged and 50
both-supported indicators per model. Each stratum is weighted by population size / sample size, so the
estimates describe all seed-1 indicators of P0 and P1e-P3e. The rule strata are excluded (they are drawn
from the both-supported population and serve only to test the rules)."""
import glob, json, sys
import numpy as np
import pandas as pd
sys.path.insert(0, "pipeline")
import revision_ind as RI  # noqa: E402

A = pd.read_csv("results_rev/adjudication.csv")
A = A[A.stratum.isin(["D", "F", "S"])].copy()
A["truth"] = A.label.isin(["FAB", "NEAR"]).astype(int)
I = pd.read_csv("results_rev/indicators.csv", low_memory=False)
I = I[(I.set == "runs") & (I.run == 1)]
pop = {}
for m, g in I.groupby("model"):
    pop[("F", m)] = int((g.sup_full == 0).sum())
    pop[("S", m)] = int(((g.sup_full == 1) & (g.sup_ref == 1)).sum())
    pop[("D", m)] = int(((g.sup_full == 1) & (g.sup_ref == 0)).sum())
n = A.groupby(["stratum", "model"]).size().to_dict()
A["w"] = [pop[(s, m)] / n[(s, m)] for s, m in zip(A.stratum, A.model)]
# judge verdicts, matched by scenario, source model and normalised indicator
ver = {}
for f in glob.glob("runs_judge/*/*.json"):
    d = json.load(open(f))
    for it in d["items"]:
        ver[(d["judge"], d["id"], d["source_model"], RI.NORMS["full"](it["indicator"]))] = it["verdict"]
A["norm"] = A.raw_form.map(RI.NORMS["full"])
judges = sorted({k[0] for k in ver})
cols = {"audit": 1 - A.primary_supported, "reference": 1 - A.reference_supported}
for j in judges:
    cols["judge:" + j] = pd.Series([{"UNSUPPORTED": 1, "SUPPORTED": 0}.get(ver.get((j, i, m, v))) for i, m, v in zip(A.id, A.model, A.norm)],
                                   index=A.index, dtype="float")


def wstats(d, pred):
    ok = pred.notna()
    d, p = d[ok], pred[ok].astype(int)
    w, t = d.w.values, d.truth.values; p = p.values
    tp = w[(p == 1) & (t == 1)].sum(); fp = w[(p == 1) & (t == 0)].sum()
    fn = w[(p == 0) & (t == 1)].sum(); tn = w[(p == 0) & (t == 0)].sum(); N = tp + fp + fn + tn
    po = (tp + tn) / N; pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / N ** 2
    return {"items": int(len(d)), "weighted_N": float(N), "accuracy": po, "kappa": (po - pe) / (1 - pe),
            "sensitivity": tp / (tp + fn) if tp + fn else float("nan"), "specificity": tn / (tn + fp) if tn + fp else float("nan"),
            "precision": tp / (tp + fp) if tp + fp else float("nan"), "true_unsupported_rate": (tp + fn) / N}


def boot(d, name, B=1000, seed=3):
    rng = np.random.default_rng(seed); ks = []
    for _ in range(B):
        parts = [g.sample(len(g), replace=True, random_state=int(rng.integers(1e9))) for _, g in d.groupby(["stratum", "model"])]
        x = pd.concat(parts)
        p = cols[name].loc[x.index]; p.index = range(len(x)); x = x.reset_index(drop=True)
        try:
            ks.append(wstats(x, p)["kappa"])
        except ZeroDivisionError:
            pass
    return [float(np.nanpercentile(ks, 2.5)), float(np.nanpercentile(ks, 97.5))]


out = {"population": {f"{s}|{m}": v for (s, m), v in pop.items()}, "by_source": {}, "pooled": {}}
for name, pred in cols.items():
    for m, g in A.groupby("model"):
        if pred.loc[g.index].notna().sum() == 0:
            continue
        out["by_source"].setdefault(m, {})[name] = wstats(g, pred.loc[g.index])
    if pred.notna().all():
        r = wstats(A, pred); r["kappa_ci"] = boot(A, name); out["pooled"][name] = r
json.dump(out, open("results_rev/validation_weighted.json", "w"), indent=1, default=float)
for k in ("by_source", "pooled"):
    for a, b in out[k].items():
        if k == "by_source":
            for nm, r in b.items():
                print(k, a, nm, r["items"], round(r["accuracy"], 4), round(r["kappa"], 3), round(r["sensitivity"], 3), round(r["specificity"], 4))
        else:
            print(k, a, b["items"], round(b["accuracy"], 4), round(b["kappa"], 3), [round(x, 3) for x in b["kappa_ci"]], round(b["sensitivity"], 3), round(b["specificity"], 4))
