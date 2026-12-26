"""Modelling analyses on the existing 1,152 summaries (no new model calls).

1. per-summary table (one row per summary)
2. sensitivity of the audit to each normalisation rule (ablation)
3. logistic regression of unsupported-indicator incidence, scenario-clustered SEs
4. paired tests between prompts and between models (exact McNemar, paired bootstrap), Holm-adjusted
5. seed-to-seed agreement for the P2 repeats

usage: python3 -I pipeline/model_analysis.py --bench bench --runs device/runs --raw /home/claude/data/otrf/raw --out results_cmes
"""
import argparse, collections, csv, glob, itertools, json, math, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metrics as M  # noqa: E402


# ---------- normaliser variants for the ablation ----------
def make_norm(hyphens=True, aliases=True):
    def f(s):
        if hyphens:
            s = s.translate(M.HYPHENS)
        s = s.lower()
        if aliases:
            for rx, rep in M.ALIASES:
                s = rx.sub(lambda _m, rep=rep: rep, s)
        return s.replace("\\\\", "\\").rstrip(".:)`'\"*\\\u201c\u201d\u2018\u2019")
    return f


def make_supported(ellipsis=True):
    def f(v, text):
        if ellipsis and M.ELLIPSIS.search(v):
            frags = [x.strip("\\ ") for x in M.ELLIPSIS.split(v)]
            frags = [x for x in frags if len(x) >= 3]
            return bool(frags) and all(x in text for x in frags)
        return v in text
    return f


VARIANTS = {
    "full": dict(hyphens=True, aliases=True, ellipsis=True),
    "no_hyphen_rule": dict(hyphens=False, aliases=True, ellipsis=True),
    "no_alias_rule": dict(hyphens=True, aliases=False, ellipsis=True),
    "no_ellipsis_rule": dict(hyphens=True, aliases=True, ellipsis=False),
    "lowercase_only": dict(hyphens=False, aliases=False, ellipsis=False),
}


def indicators(text, nrm):
    found = set()
    for typ, rx in M.IOC.items():
        for m in rx.findall(text):
            v = nrm(m)
            if typ == "file" and any(v in nrm(x) for x in M.IOC["path"].findall(text)):
                continue
            found.add((typ, v))
    return found


def load(a):
    scen = {s["id"]: s for s in M.load_bench(a.bench)}
    stats = {r["id"]: r for r in csv.DictReader(open(os.path.join(a.bench, "r2_stats.csv")))}
    r2raw = {i: open(os.path.join(a.bench, "r2", i + ".txt"), encoding="utf-8").read() for i in scen}
    outs = []
    files = [f for r in a.runs.split(",") for f in glob.glob(os.path.join(r, "*", "run*", "P*", "*.json"))]
    for f in files:
        d = json.load(open(f))
        if d["id"] in scen:
            outs.append(d)
    return scen, stats, r2raw, outs


# ---------- 1 + 2 ----------
def per_summary(scen, stats, r2raw, outs, raw_dir):
    tabs = {}
    raw_cache = {}
    for vname, cfg in VARIANTS.items():
        nrm = make_norm(cfg["hyphens"], cfg["aliases"]); sup = make_supported(cfg["ellipsis"])
        r2n = {i: nrm(t) for i, t in r2raw.items()}
        rows = []
        for d in outs:
            s = scen[d["id"]]; text = d["summary"]
            found = indicators(text, nrm)
            bad = [(t, v) for t, v in found if not sup(v, r2n[s["id"]])]
            row = {"model": d["model"], "run": int(d["run"]), "prompt": d["prompt"], "id": s["id"],
                   "n_ind": len(found), "n_unsup": len(bad), "any_unsup": int(bool(bad))}
            if vname == "full":
                if bad:
                    if s["id"] not in raw_cache:
                        raw_cache[s["id"]] = M.raw_text_of(raw_dir, s)
                    row["n_unsup_in_raw"] = sum(int(sup(v, raw_cache[s["id"]])) for _, v in bad)
                else:
                    row["n_unsup_in_raw"] = 0
                pred = set(M.TECH.findall(text)); gold = set(s["techniques"])
                tp, fp, fn = M.score(pred, gold)
                ttp, tfp, tfn = M.score(M.parents(pred), M.parents(gold))
                cs = set(M.CITE.findall(text)); valid = set(M.CITE.findall(r2raw[s["id"]]))
                st = stats[s["id"]]
                row.update({"sub_tp": tp, "sub_fp": fp, "sub_fn": fn, "tech_tp": ttp, "tech_fp": tfp, "tech_fn": tfn,
                            "sub_hit": int(tp > 0), "tech_hit": int(ttp > 0),
                            "runaway": int(d.get("done_reason") == "length"),
                            "cites": len(cs), "dangling": len(cs - valid),
                            "events": int(st["events"]), "groups": int(st["groups"]), "chars": int(st["chars"]),
                            "truncated": int(st["truncated"]), "n_gold": len(gold),
                            "out_tokens": d.get("output_tokens") or 0, "techs": " ".join(sorted(pred))})
            rows.append(row)
        tabs[vname] = rows
    return tabs


def ablation(tabs):
    out = []
    key = lambda r: (r["model"], r["prompt"])
    for vname, rows in tabs.items():
        g = collections.defaultdict(list)
        for r in rows:
            if r["run"] == 1:
                g[key(r)].append(r)
        for (m, p), rs in sorted(g.items()):
            ni = sum(r["n_ind"] for r in rs); nu = sum(r["n_unsup"] for r in rs)
            out.append({"variant": vname, "model": m, "prompt": p, "indicators": ni, "unsupported": nu,
                        "EHR": round(nu / ni, 4) if ni else None,
                        "HI": round(sum(r["any_unsup"] for r in rs) / len(rs), 4)})
    return out


# ---------- 3: logistic regression ----------
REF_MODEL = "gpt-oss:20b"


def logit(rows):
    import numpy as np
    import statsmodels.api as sm
    d = [r for r in rows if r["run"] == 1]
    others = sorted({r["model"] for r in d} - {REF_MODEL})
    names = ["const"] + [f"{m} (vs {REF_MODEL})" for m in others] + ["P1 (vs P0)", "P2 (vs P0)", "P3 (vs P0)",
             "log10 events (centred)", "input truncated", "runaway output"]
    le = np.log10([r["events"] for r in d]); le = le - le.mean()
    X = np.array([[1] + [r["model"] == m for m in others] +
                  [r["prompt"] == "P1", r["prompt"] == "P2", r["prompt"] == "P3", le[i], r["truncated"], r["runaway"]]
                  for i, r in enumerate(d)], dtype=float)
    y = np.array([r["any_unsup"] for r in d], dtype=float)
    ids = sorted({r["id"] for r in d}); groups = np.array([ids.index(r["id"]) for r in d])
    res = {"reference_model": REF_MODEL}
    k = X.shape[1]
    for label, cols in (("main", list(range(k))), ("no_runaway_term", list(range(k - 1)))):
        fit = sm.GLM(y, X[:, cols], family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": groups})
        ci = fit.conf_int()
        res[label] = [{"term": names[c], "coef": round(float(fit.params[j]), 4), "OR": round(math.exp(fit.params[j]), 3),
                       "OR_lo": round(math.exp(ci[j][0]), 3), "OR_hi": round(math.exp(ci[j][1]), 3),
                       "p": float(fit.pvalues[j])} for j, c in enumerate(cols)]
        res[label + "_n"] = int(len(y)); res[label + "_aic"] = round(float(fit.aic), 1)
        pr = fit.predict(X[:, cols]); pos = pr[y == 1]; neg = pr[y == 0]
        res[label + "_auc"] = round(float((pos[:, None] > neg[None, :]).mean() + 0.5 * (pos[:, None] == neg[None, :]).mean()), 3)
    yr = np.array([r["runaway"] for r in d], dtype=float)
    cols = list(range(k - 1))
    if yr.sum() >= 5:
        fit = sm.GLM(yr, X[:, cols], family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": groups})
        ci = fit.conf_int()
        res["runaway_model"] = [{"term": names[j], "OR": round(math.exp(fit.params[j]), 3), "OR_lo": round(math.exp(ci[j][0]), 3),
                                 "OR_hi": round(math.exp(ci[j][1]), 3), "p": float(fit.pvalues[j])} for j in cols]
    return res


# ---------- 4: paired tests ----------
def mcnemar_exact(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def micro_f1(rs, lvl="sub"):
    tp = sum(r[lvl + "_tp"] for r in rs); fp = sum(r[lvl + "_fp"] for r in rs); fn = sum(r[lvl + "_fn"] for r in rs)
    p = tp / (tp + fp) if tp + fp else 0; rc = tp / (tp + fn) if tp + fn else 0
    return 2 * p * rc / (p + rc) if p + rc else 0


def paired_boot(A, B, fn, n=2000, seed=11):
    rnd = random.Random(seed); ids = list(A)
    obs = fn([A[i] for i in ids]) - fn([B[i] for i in ids])
    diffs = []
    for _ in range(n):
        s = [ids[rnd.randrange(len(ids))] for _ in ids]
        diffs.append(fn([A[i] for i in s]) - fn([B[i] for i in s]))
    diffs.sort()
    p = 2 * min(sum(x <= 0 for x in diffs), sum(x >= 0 for x in diffs)) / n
    return obs, diffs[int(.025 * n)], diffs[int(.975 * n)], min(1.0, p)


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i]); adj = [0] * len(ps); run = 0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - k) * ps[i])); adj[i] = run
    return adj


def paired(rows):
    idx = {(r["model"], r["prompt"], r["id"]): r for r in rows if r["run"] == 1}
    models = sorted({r["model"] for r in rows}); prompts = ["P0", "P1", "P2", "P3"]
    comps = [(m, a, m, b) for m in models for a, b in itertools.combinations(prompts, 2)]
    comps += [(m1, p, m2, p) for p in prompts for m1, m2 in itertools.combinations(models, 2)]
    hi = lambda rs: sum(r["any_unsup"] for r in rs) / len(rs)
    out = []
    for m1, p1, m2, p2 in comps:
        A = {i: r for (m, p, i), r in idx.items() if m == m1 and p == p1}
        B = {i: r for (m, p, i), r in idx.items() if m == m2 and p == p2}
        ids = sorted(set(A) & set(B)); A = {i: A[i] for i in ids}; B = {i: B[i] for i in ids}
        b = sum(A[i]["sub_hit"] and not B[i]["sub_hit"] for i in ids); c = sum(B[i]["sub_hit"] and not A[i]["sub_hit"] for i in ids)
        bh = sum(A[i]["any_unsup"] and not B[i]["any_unsup"] for i in ids); ch = sum(B[i]["any_unsup"] and not A[i]["any_unsup"] for i in ids)
        f = paired_boot(A, B, micro_f1)
        out.append({"A": f"{m1} {p1}", "B": f"{m2} {p2}", "n": len(ids),
                    "hit_A": round(sum(A[i]["sub_hit"] for i in ids) / len(ids), 3),
                    "hit_B": round(sum(B[i]["sub_hit"] for i in ids) / len(ids), 3),
                    "hit_disc_A_only": b, "hit_disc_B_only": c, "p_hit": mcnemar_exact(b, c),
                    "HI_A": round(hi(list(A.values())), 3), "HI_B": round(hi(list(B.values())), 3),
                    "HI_disc_A_only": bh, "HI_disc_B_only": ch, "p_HI": mcnemar_exact(bh, ch),
                    "dF1": round(f[0], 3), "dF1_lo": round(f[1], 3), "dF1_hi": round(f[2], 3), "p_F1": f[3]})
    for k in ("p_hit", "p_HI", "p_F1"):
        adj = holm([r[k] for r in out])
        for r, v in zip(out, adj):
            r[k + "_holm"] = round(v, 4); r[k] = round(r[k], 4)
    return out


# ---------- 5: seed agreement ----------
def seeds(rows):
    out = []
    g = collections.defaultdict(dict)
    for r in rows:
        if r["prompt"] == "P2":
            g[(r["model"], r["id"])][r["run"]] = r
    for m in sorted({k[0] for k in g}):
        items = [v for k, v in g.items() if k[0] == m and len(v) == 3]
        if not items:
            continue
        jac, agree_unsup, agree_hit, ident = [], 0, 0, 0
        for v in items:
            sets = [set(v[k]["techs"].split()) for k in (1, 2, 3)]
            for a, b in itertools.combinations(sets, 2):
                u = a | b; jac.append(len(a & b) / len(u) if u else 1.0)
            agree_unsup += int(len({v[k]["any_unsup"] for k in (1, 2, 3)}) == 1)
            agree_hit += int(len({v[k]["sub_hit"] for k in (1, 2, 3)}) == 1)
            ident += int(len({v[k]["techs"] for k in (1, 2, 3)}) == 1)
        # Fleiss kappa for the binary any_unsup label over 3 seeds
        n = len(items); P = []
        p1 = sum(v[k]["any_unsup"] for v in items for k in (1, 2, 3)) / (3 * n)
        for v in items:
            c1 = sum(v[k]["any_unsup"] for k in (1, 2, 3)); c0 = 3 - c1
            P.append((c1 * (c1 - 1) + c0 * (c0 - 1)) / 6)
        Pbar = sum(P) / n; Pe = p1 ** 2 + (1 - p1) ** 2
        kappa = (Pbar - Pe) / (1 - Pe) if Pe < 1 else 1.0
        out.append({"model": m, "scenarios": n, "mean_pairwise_jaccard_techniques": round(sum(jac) / len(jac), 3),
                    "identical_technique_sets_all3": ident, "unsup_label_agree_all3": agree_unsup,
                    "hit_label_agree_all3": agree_hit, "fleiss_kappa_unsup": round(kappa, 3)})
    return out


def write(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", default="bench"); ap.add_argument("--runs", default="device/runs")
    ap.add_argument("--raw", default="raw"); ap.add_argument("--out", default="results_cmes")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    scen, stats, r2raw, outs = load(a)
    print("summaries", len(outs))
    tabs = per_summary(scen, stats, r2raw, outs, a.raw)
    write(os.path.join(a.out, "per_summary.csv"), tabs["full"])
    write(os.path.join(a.out, "ablation.csv"), ablation(tabs))
    lg = logit(tabs["full"]); json.dump(lg, open(os.path.join(a.out, "logit.json"), "w"), indent=1)
    write(os.path.join(a.out, "paired_tests.csv"), paired(tabs["full"]))
    write(os.path.join(a.out, "seed_agreement.csv"), seeds(tabs["full"]))
    print("done")
