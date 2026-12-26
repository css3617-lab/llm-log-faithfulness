"""Revision: Sigma baselines with and without the SigmaHQ rules that cite the OTRF datasets."""
import json, re, sys
sys.path.insert(0, "pipeline")
import metrics as M  # noqa: E402

scen = M.load_bench("bench")
det = json.load(open("baselines/sigma_detections.json"))
cit = set(json.load(open("results_rev/sigma_rules_citing_otrf.json")))


def tags(ds):
    out = set()
    for x in ds:
        for t in x.get("tags") or []:
            m = re.fullmatch(r"attack\.t(\d{4})(?:\.(\d{3}))?", t)
            if m:
                out.add("T" + m.group(1) + ("." + m.group(2) if m.group(2) else ""))
    return out


strict = lambda x: x.get("level") in ("medium", "high", "critical") and "detection.threat-hunting" not in (x.get("tags") or [])
rows = []
for name, filt in (("all fired rules", lambda x: True), ("medium+ without threat-hunting", strict)):
    for excl in (False, True):
        def pred(s, filt=filt, excl=excl):
            ds = [x for d in s["dirs"] for x in det.get(d, []) if filt(x) and not (excl and (x.get("id") or x.get("rule_id")) in cit)]
            return tags(ds)
        r = M.report(f"Sigma, {name}" + (", excluding rules citing OTRF" if excl else ""), M.eval_sets(scen, pred))
        rows.append(r)
M.write_csv("results_rev/baselines.csv", rows)
for r in rows:
    print(r["system"], r["tech_f1"], r["tech_hit_rate"], r["tech_pred_per_scenario"])
