"""Revision, step 3: all tables of the revised manuscript from results_rev/summaries.csv and indicators.csv.

usage: python3 -I pipeline/revision_analysis.py --main neutral|orig
"""
import argparse, itertools, json, math, os, random, sys
import numpy as np
import pandas as pd
import statsmodels.api as sm

OUT = "results_rev"
MAIN_PROMPTS = {"orig": ["P0", "P1", "P2", "P3"], "neutral": ["P0", "P1n", "P2n", "P3n"]}
VARIANTS = ["full", "no_hyphen_rule", "no_alias_rule", "no_ellipsis_rule", "lowercase_only"]
REF = "gpt-oss:20b"


def load(main):
    S = pd.read_csv(f"{OUT}/summaries.csv"); I = pd.read_csv(f"{OUT}/indicators.csv", low_memory=False)
    S["techs"] = S["techs"].fillna(""); S["verdict"] = S["verdict"].fillna("")
    def keep(d):
        p0 = (d.prompt == "P0") & (d.run == 1) & d.set.isin(["runs", "runs_api"])
        if main == "orig":
            rest = d.set.isin(["runs", "runs_api"]) & (d.run == 1) & d.prompt.isin(MAIN_PROMPTS[main][1:])
        else:
            rest = ((d.set == "runs_rev") | ((d.set == "runs_api") & d.prompt.str.endswith("n"))) & (d.run == 1) & d.prompt.isin(MAIN_PROMPTS[main][1:])
        return d[p0 | rest]
    return S, I, keep(S).copy(), keep(I).copy()


def micro(rs, lvl="tech"):
    tp, fp, fn = rs[lvl + "_tp"].sum(), rs[lvl + "_fp"].sum(), rs[lvl + "_fn"].sum()
    p = tp / (tp + fp) if tp + fp else 0.0; r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def boot(rs, fn, n=2000, seed=7):
    rnd = np.random.default_rng(seed); idx = np.arange(len(rs)); vals = []
    arr = rs.reset_index(drop=True)
    for _ in range(n):
        vals.append(fn(arr.iloc[rnd.integers(0, len(idx), len(idx))]))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def ehr(ind):
    return (1 - ind.sup_full).sum() / len(ind) if len(ind) else float("nan")


def condition_table(M, IM):
    rows = []
    for (m, p), g in M.groupby(["model", "prompt"]):
        gi = IM[(IM.model == m) & (IM.prompt == p)]
        ok = g[g.runaway == 0]; oki = gi[gi.runaway == 0]
        limit = 250 if p == "P0" else 350
        hi = lambda d: (d.n_unsup_full > 0).mean()
        rows.append({"model": m, "prompt": p, "n": len(g), "indicators": len(gi), "unsupported": int((1 - gi.sup_full).sum()),
                     "EHR": ehr(gi), "EHR_ci": boot(g.assign(), lambda d: d.n_unsup_full.sum() / max(1, d.n_ind_full.sum())),
                     "EHR_completed": ehr(oki), "HI": hi(g), "HI_ci": boot(g, hi), "HI_completed": hi(ok),
                     "unsup_in_raw_only": int(((gi.sup_full == 0) & (gi.in_raw == 1)).sum()),
                     "runaway": int(g.runaway.sum()), "summ_nonexistent_id": int((g.ids_nonexistent > 0).sum()),
                     "median_tech_ids": float(g.n_tech.median()),
                     "dangling_share": g.dangling.sum() / g.cites.sum() if g.cites.sum() else None,
                     "dangling_share_completed": ok.dangling.sum() / ok.cites.sum() if ok.cites.sum() else None,
                     "cited_ids": int(g.cites.sum()), "dangling_ids": int(g.dangling.sum()),
                     "verdict_mal": int((g.verdict == "malicious").sum()), "verdict_unclear": int((g.verdict == "unclear").sum()),
                     "verdict_benign": int((g.verdict == "benign").sum()), "verdict_none": int((g.verdict == "").sum()),
                     "median_words_completed": float(ok.words.median()) if len(ok) else None,
                     "over_word_limit_completed": float((ok.words > limit).mean()) if len(ok) else None,
                     "example_id_summaries": int(g.example_id.sum())})
    return pd.DataFrame(rows)


def technique_table(M):
    rows = []
    for (m, p), g in M.groupby(["model", "prompt"]):
        for subset, d in (("all", g), ("completed", g[g.runaway == 0])):
            if not len(d):
                continue
            P, R, F = micro(d); _, _, Fs = micro(d, "sub")
            rows.append({"model": m, "prompt": p, "subset": subset, "n": len(d), "pred_per_scenario": d.n_tech.mean(),
                         "precision": P, "recall": R, "F1": F, "F1_ci": boot(d, lambda x: micro(x)[2]),
                         "hit": d.tech_hit.mean(), "subF1": Fs, "subF1_ci": boot(d, lambda x: micro(x, "sub")[2]),
                         "low_support": int((d.tech_tp.sum() + d.tech_fp.sum()) < 30)})
    return pd.DataFrame(rows)


def sensitivity(M):
    rows = []
    for (m, p), g in M.groupby(["model", "prompt"]):
        for v in VARIANTS:
            for half, h in (("all", g), ("odd", g[g.id.rank(method="dense") % 2 == 1]), ("even", g[g.id.rank(method="dense") % 2 == 0])):
                rows.append({"model": m, "prompt": p, "variant": v, "half": half,
                             "EHR": h["n_unsup_" + v].sum() / max(1, h["n_ind_" + v].sum()), "HI": (h["n_unsup_" + v] > 0).mean()})
    return pd.DataFrame(rows)


def notation(IM):
    """how often each model writes an indicator in a notation that differs from the input's:
    the share of its indicators that are supported only because of one normalisation rule"""
    rows = []
    for m, g in IM.groupby("model"):
        ok = g.sup_full == 1
        rows.append({"model": m, "indicators": len(g), "registry_share": float((g.type == "registry").mean()),
                     "alias_dependent": float((ok & (g.sup_no_alias_rule == 0)).mean()),
                     "ellipsis_dependent": float((ok & (g.sup_no_ellipsis_rule == 0)).mean()),
                     "elided": float((g.elided == 1).mean()),
                     "any_rule_dependent": float((ok & (g.sup_lowercase_only == 0)).mean()),
                     "registry_alias_dependent": float((ok & (g.sup_no_alias_rule == 0))[g.type == "registry"].mean())})
    return pd.DataFrame(rows)


def glm(y, X, groups, names):
    fit = sm.GLM(y, X, family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": groups})
    ci = fit.conf_int()
    pr = fit.predict(X); pos = pr[y == 1]; neg = pr[y == 0]
    auc = float((pos[:, None] > neg[None, :]).mean() + 0.5 * (pos[:, None] == neg[None, :]).mean()) if len(pos) and len(neg) else None
    return {"terms": [{"term": n, "OR": math.exp(fit.params[j]), "lo": math.exp(ci[j][0]), "hi": math.exp(ci[j][1]),
                       "p": float(fit.pvalues[j])} for j, n in enumerate(names)], "n": int(len(y)), "aic": float(fit.aic),
            "auc": auc, "clusters": int(len(set(groups)))}


def design(d, prompts, extra):
    models = sorted(set(d.model) - {REF})
    le = np.log10(d.events.values.astype(float)); le = le - le.mean()
    cov = (d.kept / d.groups).values; cov = cov - cov.mean()
    cols = [np.ones(len(d))] + [(d.model == m).values for m in models] + [(d.prompt == p).values for p in prompts[1:]]
    names = ["const"] + [f"{m} (vs {REF})" for m in models] + [f"{p} (vs P0)" for p in prompts[1:]]
    for k in extra:
        if k == "log_events":
            cols.append(le); names.append("event count, per tenfold increase")
        elif k == "coverage":
            cols.append(cov * 10); names.append("share of event groups kept, per 0.1")
        elif k == "log_nind":
            v = np.log2(d.n_ind_full.values.astype(float)); cols.append(v - v.mean()); names.append("indicators per summary, per doubling")
        elif k.startswith("type_"):
            cols.append((d.type == k[5:]).values); names.append(f"indicator type {k[5:]} (vs file)")
    X = np.column_stack(cols).astype(float)
    ids = sorted(set(d.id)); groups = np.array([ids.index(i) for i in d.id])
    return X, names, groups


def regressions(M, IM, prompts):
    res = {}
    S = M.set_index("summary")
    for label, sub in (("indicator_completed", IM[IM.runaway == 0]), ("indicator_all", IM)):
        d = sub.merge(S[["events", "groups", "kept"]], left_on="summary", right_index=True)
        X, names, g = design(d, prompts, ["log_events", "coverage", "type_path", "type_registry", "type_hash", "type_ipv4"])
        res[label] = glm((1 - d.sup_full).values.astype(float), X, g, names)
    d = M[(M.n_ind_full > 0) & (M.runaway == 0)]
    X, names, g = design(d, prompts, ["log_nind", "log_events", "coverage"])
    res["summary_HI_completed_exposure"] = glm((d.n_unsup_full > 0).values.astype(float), X, g, names)
    X, names, g = design(d, prompts, ["log_events", "coverage"])
    res["summary_HI_completed_no_exposure"] = glm((d.n_unsup_full > 0).values.astype(float), X, g, names)
    X, names, g = design(M, prompts, ["log_events", "coverage"])
    res["runaway"] = glm(M.runaway.values.astype(float), X, g, names)
    return res


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i]); adj = [0] * len(ps); run = 0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - k) * ps[i])); adj[i] = run
    return adj


def paired_boot(A, B, n=2000, seed=11):
    rnd = random.Random(seed); ids = list(A.index)
    f = lambda X, s: micro(X.loc[s])[2]
    obs = f(A, ids) - f(B, ids); diffs = []
    for _ in range(n):
        s = [ids[rnd.randrange(len(ids))] for _ in ids]; diffs.append(f(A, s) - f(B, s))
    diffs.sort()
    return obs, diffs[int(.025 * n)], diffs[int(.975 * n)], min(1.0, 2 * min(sum(x <= 0 for x in diffs), sum(x >= 0 for x in diffs)) / n)


def paired(M, prompts):
    idx = {(r.model, r.prompt): g.set_index("id") for (r_m, r_p), g in M.groupby(["model", "prompt"]) for r in [g.iloc[0]]}
    models = sorted(M.model.unique())
    comps = [(m, a, m, b) for m in models for a, b in itertools.combinations(prompts, 2)]
    comps += [(a, p, b, p) for a, b in itertools.combinations(models, 2) for p in prompts]
    out = []
    for m1, p1, m2, p2 in comps:
        A, B = idx[(m1, p1)], idx[(m2, p2)]; ids = sorted(set(A.index) & set(B.index)); A, B = A.loc[ids], B.loc[ids]
        ha, hb = A.tech_hit.values, B.tech_hit.values; ua, ub = (A.n_unsup_full > 0).values, (B.n_unsup_full > 0).values
        f = paired_boot(A, B)
        out.append({"A": f"{m1} {p1}", "B": f"{m2} {p2}", "n": len(ids), "hit_A": ha.mean(), "hit_B": hb.mean(),
                    "hit_A_only": int((ha & ~hb.astype(bool)).sum()), "hit_B_only": int((hb & ~ha.astype(bool)).sum()),
                    "HI_A": ua.mean(), "HI_B": ub.mean(), "HI_A_only": int((ua & ~ub).sum()), "HI_B_only": int((ub & ~ua).sum()),
                    "dF1": f[0], "dF1_lo": f[1], "dF1_hi": f[2], "p_F1": f[3]})
    for r in out:
        r["p_hit"] = mcnemar(r["hit_A_only"], r["hit_B_only"]); r["p_HI"] = mcnemar(r["HI_A_only"], r["HI_B_only"])
    for k in ("p_hit", "p_HI", "p_F1"):
        for r, v in zip(out, holm([r[k] for r in out])):
            r[k + "_holm"] = v
    return pd.DataFrame(out)


def agreement(S, setname, prompt):
    out = []
    d = S[(S.set == setname) & (S.prompt == prompt)]
    for m, g in d.groupby("model"):
        runs = sorted(g.run.unique())
        if len(runs) < 3:
            continue
        piv = {r: g[g.run == r].set_index("id") for r in runs}
        ids = sorted(set.intersection(*[set(p.index) for p in piv.values()]))
        jac, same_set, ag_u, ag_h = [], 0, 0, 0
        for i in ids:
            sets = [set(piv[r].loc[i, "techs"].split()) for r in runs]
            for a, b in itertools.combinations(sets, 2):
                u = a | b; jac.append(len(a & b) / len(u) if u else 1.0)
            same_set += int(len({frozenset(s) for s in sets}) == 1)
            ag_u += int(len({int(piv[r].loc[i, "n_unsup_full"] > 0) for r in runs}) == 1)
            ag_h += int(len({int(piv[r].loc[i, "tech_hit"]) for r in runs}) == 1)
        lab = np.array([[int(piv[r].loc[i, "n_unsup_full"] > 0) for r in runs] for i in ids])
        n, k = lab.shape; p1 = lab.mean(); c1 = lab.sum(1); P = (c1 * (c1 - 1) + (k - c1) * (k - c1 - 1)) / (k * (k - 1))
        Pe = p1 ** 2 + (1 - p1) ** 2; kappa = (P.mean() - Pe) / (1 - Pe) if Pe < 1 else 1.0
        per_run = []
        for r in runs:
            x = piv[r].loc[ids]; P_, R_, F_ = micro(x)
            per_run.append({"HI": float((x.n_unsup_full > 0).mean()), "F1": F_, "hit": float(x.tech_hit.mean()),
                            "runaway": int(x.runaway.sum()),
                            "EHR": float(x.n_unsup_full.sum() / max(1, x.n_ind_full.sum()))})
        ident = 0
        out.append({"set": setname, "prompt": prompt, "model": m, "scenarios": len(ids), "jaccard": float(np.mean(jac)),
                    "same_technique_set": same_set, "fabrication_label_agree": ag_u, "hit_label_agree": ag_h,
                    "fleiss_kappa": float(kappa), "per_run": per_run})
    return out


def anchoring(S):
    """same structured prompts with (runs P1-P3) and without (runs_rev P1n-P3n) the example id"""
    out = {}; copies = []
    for m in sorted(S.model.unique()):
        for pe, pn_ in (("P1", "P1n"), ("P2", "P2n"), ("P3", "P3n")):
            A = S[S.set.isin(["runs", "runs_api"]) & (S.run == 1) & (S.model == m) & (S.prompt == pe)].set_index("id")
            B = S[S.set.isin(["runs_rev", "runs_api"]) & (S.run == 1) & (S.model == m) & (S.prompt == pn_)].set_index("id")
            ids = sorted(set(A.index) & set(B.index))
            if not ids:
                continue
            A, B = A.loc[ids], B.loc[ids]
            ea, eb = A.example_id.values.astype(bool), B.example_id.values.astype(bool)
            ha, hb = A.tech_hit.values.astype(bool), B.tech_hit.values.astype(bool)
            ua, ub = (A.n_unsup_full > 0).values, (B.n_unsup_full > 0).values
            out[f"{m}|{pe}|{pn_}"] = {"n": len(ids), "ex_e": int(ea.sum()), "ex_n": int(eb.sum()), "p_ex": mcnemar(int((ea & ~eb).sum()), int((eb & ~ea).sum())),
                                      "F1_e": micro(A)[2], "F1_n": micro(B)[2], "P_e": micro(A)[0], "P_n": micro(B)[0],
                                      "hit_e": float(ha.mean()), "hit_n": float(hb.mean()), "p_hit": mcnemar(int((ha & ~hb).sum()), int((hb & ~ha).sum())),
                                      "HI_e": float(ua.mean()), "HI_n": float(ub.mean()), "p_HI": mcnemar(int((ua & ~ub).sum()), int((ub & ~ua).sum())),
                                      "run_e": int(A.runaway.sum()), "run_n": int(B.runaway.sum()),
                                      "nonex_e": int((A.ids_nonexistent > 0).sum()), "nonex_n": int((B.ids_nonexistent > 0).sum()),
                                      "t1059001_gold": int(sum("T1059.001" in g for g in [""] )),
                                      "dF1": paired_boot(A, B)}
            copies.append(ea.mean())
    return out, copies


def tech_excluding_noncurrent(M):
    att = json.load(open("results/attack_ids.json")); cur = set(att["current"])
    scen = json.load(open("bench/scenarios.json"))
    bad = {s["id"] for s in scen if any(t not in cur for t in s["techniques"])}
    d = []
    for (m, p), g in M.groupby(["model", "prompt"]):
        d.append(abs(micro(g)[2] - micro(g[~g.id.isin(bad)])[2]))
    return {"excluded_scenarios": len(bad), "max_abs_dF1": float(max(d))}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--main", default="orig"); a = ap.parse_args()
    S, I, M, IM = load(a.main)
    prompts = MAIN_PROMPTS[a.main]
    tag = a.main
    condition_table(M, IM).to_csv(f"{OUT}/{tag}_conditions.csv", index=False)
    technique_table(M).to_csv(f"{OUT}/{tag}_techniques.csv", index=False)
    sensitivity(M).to_csv(f"{OUT}/{tag}_sensitivity.csv", index=False)
    notation(IM).to_csv(f"{OUT}/{tag}_notation.csv", index=False)
    json.dump(regressions(M, IM, prompts), open(f"{OUT}/{tag}_regressions.json", "w"), indent=1)
    paired(M, prompts).to_csv(f"{OUT}/{tag}_paired.csv", index=False)
    agr = agreement(S, "runs", "P2")
    if (S.set == "runs_t07").any():
        agr += agreement(S, "runs_t07", "P2n")
    json.dump(agr, open(f"{OUT}/agreement.json", "w"), indent=1)
    json.dump(tech_excluding_noncurrent(M), open(f"{OUT}/{tag}_tech_excl.json", "w"), indent=1)
    if (S.set == "runs_rev").any() or (S.prompt == "P1n").any():
        an, copies = anchoring(S)
        json.dump(an, open(f"{OUT}/anchoring_raw.json", "w"), indent=1, default=float)
    print("ok", tag, len(M), len(IM))


if __name__ == "__main__":
    main()
