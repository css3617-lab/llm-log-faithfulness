"""Revision, step 1: one row per extracted indicator, for every summary in the given run folders.

For each indicator: support by the primary checker (substring after normalisation) under the full
operator and with each rule removed, support by an independent reference checker (field-boundary
matching within one event line), and presence in the raw logs.

usage: python3 -I pipeline/revision_ind.py --runs runs,runs_rev,runs_t07 --raw <raw_dir> --out results_rev
"""
import argparse, csv, glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metrics as M            # noqa: E402
import model_analysis as MA    # noqa: E402

VARIANTS = MA.VARIANTS                       # full, no_hyphen_rule, no_alias_rule, no_ellipsis_rule, lowercase_only
NORMS = {k: MA.make_norm(v["hyphens"], v["aliases"]) for k, v in VARIANTS.items()}
SUPS = {k: MA.make_supported(v["ellipsis"]) for k, v in VARIANTS.items()}


def norm_line(s):
    """the analytic equivalences only (hyphens, case, registry aliases), without trimming"""
    s = s.translate(M.HYPHENS).lower()
    for rx, rep in M.ALIASES:
        s = rx.sub(lambda _m, rep=rep: rep, s)
    return s.replace("\\\\", "\\")


LB = r"(?<![a-z0-9_.$\-])"
LA = r"(?![a-z0-9_.])"


def ref_supported(v, lines, open_end=False):
    """independent reference checker: the indicator must occur as a whole field value, path
    component sequence or token inside a single event line (no match across a token boundary);
    an elided indicator needs all its fragments in one line, in order."""
    if M.ELLIPSIS.search(v):
        frags = [f.strip("\\ ") for f in M.ELLIPSIS.split(v)]
        frags = [f for f in frags if len(f) >= 3]
        if not frags:
            return False
        lead = "" if M.ELLIPSIS.match(v.strip()) else LB
        tail = "" if (open_end or re.search(r"(\u2026|\.\.\.)\W*$", v)) else LA
        rx = re.compile(lead + r".*?".join(re.escape(f) for f in frags) + tail)
    else:
        rx = re.compile(LB + re.escape(v) + ("" if open_end else LA))
    return any(rx.search(l) for l in lines)


def extract(text, variant="full"):
    """indicators keyed by their normalised form, keeping the first raw spelling. With the hyphen
    rule on, Unicode hyphens are mapped to ASCII before extraction, so that a name such as
    'Collection\u2011Start.ps1' is extracted whole and not as 'Start.ps1'."""
    nrm = NORMS[variant]
    if VARIANTS[variant]["hyphens"]:
        text = text.translate(M.HYPHENS)
    paths = [nrm(x) for x in M.IOC["path"].findall(text)]
    found = {}
    for typ, rx in M.IOC.items():
        for mo in rx.finditer(text):
            m = mo.group(0); v = nrm(m)
            if typ == "file" and any(v in p for p in paths):
                continue
            # a wildcard written right after the indicator ("..._PSScriptPolicyTest_*") makes it a prefix
            wild = text[mo.end():mo.end() + 1] == "*" or m.rstrip().endswith("*")
            if (typ, v) not in found:
                found[(typ, v)] = (m, wild)
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", default="bench"); ap.add_argument("--runs", default="runs")
    ap.add_argument("--raw", required=True); ap.add_argument("--out", default="results_rev")
    a = ap.parse_args()
    scen = {s["id"]: s for s in M.load_bench(a.bench)}
    r2raw = {i: open(os.path.join(a.bench, "r2", i + ".txt"), encoding="utf-8").read() for i in scen}
    r2v = {k: {i: NORMS[k](t) for i, t in r2raw.items()} for k in VARIANTS}
    r2lines = {i: [norm_line(l) for l in t.splitlines()] for i, t in r2raw.items()}
    raw_cache = {}
    att = json.load(open(os.path.join(os.path.dirname(a.bench) or ".", "results", "attack_ids.json")))
    cur, dep = set(att["current"]), set(att["deprecated_or_revoked"])
    stats = {r["id"]: r for r in csv.DictReader(open(os.path.join(a.bench, "r2_stats.csv")))}
    rows, summ = [], []
    for rd in a.runs.split(","):
        for f in sorted(glob.glob(os.path.join(rd, "*", "run*", "P*", "*.json"))):
            d = json.load(open(f))
            if d["id"] not in scen:
                continue
            sid = d["id"]; text = d["summary"]
            temp = d.get("temperature", 0) or 0
            key = f"{os.path.basename(rd)}|{d['model']}|{d['prompt']}|{d['run']}|{sid}"
            found = extract(text)
            per_var = {}
            for k in VARIANTS:
                fk = found if k == "full" else extract(text, k)
                per_var["n_ind_" + k] = len(fk)
                per_var["n_unsup_" + k] = sum(1 for (t, v), (m, w) in fk.items() if not SUPS[k](v, r2v[k][sid]))
            runaway = int(d.get("done_reason") == "length")
            pred = set(M.TECH.findall(text)); gold = set(scen[sid]["techniques"])
            tp, fp, fn = M.score(pred, gold); ttp, tfp, tfn = M.score(M.parents(pred), M.parents(gold))
            cs = set(M.CITE.findall(text)); valid = set(M.CITE.findall(r2raw[sid]))
            vm = re.search(r"verdict\W*\s*(malicious|benign|unclear)", text, re.I)
            st = stats[sid]
            summ.append({"summary": key, "set": os.path.basename(rd), "model": d["model"], "prompt": d["prompt"],
                         "run": d["run"], "temperature": temp, "id": sid, "runaway": runaway,
                         "words": len(re.findall(r"\S+", text)), "out_tokens": d.get("output_tokens") or 0,
                         "n_ind": len(found), **per_var,
                         "techs": " ".join(sorted(pred)), "n_tech": len(pred),
                         "sub_tp": tp, "sub_fp": fp, "sub_fn": fn, "tech_tp": ttp, "tech_fp": tfp, "tech_fn": tfn,
                         "tech_hit": int(ttp > 0), "sub_hit": int(tp > 0),
                         "ids_nonexistent": len(pred - cur - dep), "ids_deprecated": len(pred & dep),
                         "example_id": int("T1059.001" in pred),
                         "cites": len(cs), "dangling": len(cs - valid),
                         "verdict": vm.group(1).lower() if vm else "",
                         "events": int(st["events"]), "groups": int(st["groups"]), "kept": int(st["kept"]),
                         "truncated": int(st["truncated"])})
            for (typ, v), (rawm, wild) in found.items():
                r = {"summary": key, "set": os.path.basename(rd), "model": d["model"], "prompt": d["prompt"],
                     "run": d["run"], "temperature": temp, "id": sid, "runaway": runaway, "type": typ,
                     "indicator": v, "raw_form": rawm, "wildcard": int(wild), "elided": int(bool(M.ELLIPSIS.search(v)))}
                for k in VARIANTS:
                    r["sup_" + k] = int(SUPS[k](NORMS[k](rawm), r2v[k][sid]))
                r["sup_ref"] = int(ref_supported(v, r2lines[sid], open_end=wild))
                if not r["sup_full"] or not r["sup_ref"]:
                    if sid not in raw_cache:
                        raw_cache[sid] = M.raw_text_of(a.raw, scen[sid])
                    r["in_raw"] = int(M.supported(v, raw_cache[sid]))
                else:
                    r["in_raw"] = ""
                rows.append(r)
    os.makedirs(a.out, exist_ok=True)
    MA.write(os.path.join(a.out, "indicators.csv"), rows)
    MA.write(os.path.join(a.out, "summaries.csv"), summ)
    print("summaries", len(summ), "indicators", len(rows))


if __name__ == "__main__":
    main()
