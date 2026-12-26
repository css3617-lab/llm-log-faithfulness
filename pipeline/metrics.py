"""Automatic pilot metrics: ATT&CK mapping (RQ2) and entity hallucination (H1, part of RQ1).

usage:
  python3 metrics.py baselines --bench bench --sigma sigma --out results
  python3 metrics.py llm --bench bench --runs runs --out results
"""
import argparse, collections, csv, glob, json, os, random, re

TECH = re.compile(r"\bT\d{4}(?:\.\d{3})?\b")
IOC = {
    "ipv4": re.compile(r"\b(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}\b"),
    "hash": re.compile(r"\b(?:[a-fA-F0-9]{64}|[a-fA-F0-9]{40}|[a-fA-F0-9]{32})\b"),
    "path": re.compile(r"\b[A-Za-z]:\\[^\s\"'`<>|,;()\[\]*]+"),
    "registry": re.compile(r"\b(?:HKLM|HKCU|HKU|HKCR|HKEY_[A-Z_]+)\\[^\s\"'`<>|,;()\[\]*]+"),
    "file": re.compile(r"\b[\w.-]+\.(?:exe|dll|ps1|bat|vbs|js|hta|sct|lnk|sys|msi|cmd|xsl|inf|cpl)\b", re.I),
}
CITE = re.compile(r"\bE\d{4}\b")


HYPHENS = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2212": "-"})
ALIASES = [(re.compile(r"\\registry\\machine\\"), "hklm\\"), (re.compile(r"\\registry\\user\\"), "hku\\"),
           (re.compile(r"hkey_local_machine\\"), "hklm\\"), (re.compile(r"hkey_current_user\\"), "hkcu\\"),
           (re.compile(r"hkey_users\\"), "hku\\"), (re.compile(r"\\controlset00\d\\"), "\\currentcontrolset\\"),
           # PowerShell registry-provider drives (HKLM:\...) written in conventional form
           (re.compile(r"\bhklm:\\"), "hklm\\"), (re.compile(r"\bhkcu:\\"), "hkcu\\"),
           (re.compile(r"\bhku:\\"), "hku\\"), (re.compile(r"\bhkcr:\\"), "hkcr\\")]


def norm(s):
    s = s.translate(HYPHENS).lower()
    for rx, rep in ALIASES:
        s = rx.sub(lambda _m, rep=rep: rep, s)
    return s.replace("\\\\", "\\").rstrip(".:)`'\"*\\\u201c\u201d\u2018\u2019")


ELLIPSIS = re.compile(r"\u2026|\.\.\.")


def supported(v, text):
    """an indicator is supported when it occurs in the text; an elided indicator ("hku\\...\\run")
    is supported when every fragment of three or more characters occurs"""
    if ELLIPSIS.search(v):
        frags = [f.strip("\\ ") for f in ELLIPSIS.split(v)]
        frags = [f for f in frags if len(f) >= 3]
        return bool(frags) and all(f in text for f in frags)
    return v in text


def parents(ts):
    return {t.split(".")[0] for t in ts}


def score(pred, gold):
    """micro counts + per-scenario values for one level"""
    tp = len(pred & gold)
    return tp, len(pred) - tp, len(gold) - tp


def summarise(rows, level):
    TP = sum(r[level][0] for r in rows); FP = sum(r[level][1] for r in rows); FN = sum(r[level][2] for r in rows)
    p = TP / (TP + FP) if TP + FP else 0.0
    r = TP / (TP + FN) if TP + FN else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    hit = sum(1 for x in rows if x[level][0] > 0) / len(rows)
    npred = sum(x[level][0] + x[level][1] for x in rows) / len(rows)
    return {"precision": p, "recall": r, "f1": f, "hit_rate": hit, "pred_per_scenario": npred}


def boot_ci(rows, level, stat="f1", n=2000, seed=7):
    rnd = random.Random(seed)
    vals = []
    for _ in range(n):
        s = [rows[rnd.randrange(len(rows))] for _ in rows]
        vals.append(summarise(s, level)[stat])
    vals.sort()
    return vals[int(0.025 * n)], vals[int(0.975 * n)]


def load_bench(bench):
    scen = [s for s in json.load(open(os.path.join(bench, "scenarios.json")))
            if os.path.getsize(os.path.join(bench, "r2", s["id"] + ".txt")) > 0]
    return scen


def eval_sets(scen, pred_of):
    rows = []
    for s in scen:
        pred = pred_of(s)
        gold = set(s["techniques"])
        rows.append({"id": s["id"], "sub": score(pred, gold), "tech": score(parents(pred), parents(gold))})
    return rows


def report(name, rows):
    out = {"system": name, "n": len(rows)}
    for lvl in ("tech", "sub"):
        m = summarise(rows, lvl)
        lo, hi = boot_ci(rows, lvl)
        for k, v in m.items():
            out[f"{lvl}_{k}"] = round(v, 4)
        out[f"{lvl}_f1_ci"] = f"[{lo:.3f}, {hi:.3f}]"
    return out


def baselines(a):
    scen = load_bench(a.bench)
    res = []
    # leave-one-out frequency baseline: most frequent techniques among the other scenarios
    for k in (1, 3):
        def pred(s, k=k):
            c = collections.Counter(t for x in scen if x["id"] != s["id"] for t in x["techniques"])
            return {t for t, _ in c.most_common(k)}
        res.append(report(f"Frequency top-{k} (leave-one-out)", eval_sets(scen, pred)))
    # Sigma baseline: ATT&CK tags of the SigmaHQ rules that fired on the scenario's logs
    fired = {}
    for s in scen:
        dets = []
        for d in s["dirs"]:
            f = os.path.join(a.sigma, d + ".json")
            if os.path.exists(f):
                dets += json.load(open(f))
        fired[s["id"]] = dets
    missing = [s["id"] for s in scen if not fired[s["id"]]]

    def tags(dets):
        out = set()
        for x in dets:
            for t in x.get("tags") or []:
                m = re.fullmatch(r"attack\.t(\d{4})(?:\.(\d{3}))?", t)
                if m:
                    out.add("T" + m.group(1) + ("." + m.group(2) if m.group(2) else ""))
        return out
    res.append(report("Sigma, all fired rules", eval_sets(scen, lambda s: tags(fired[s["id"]]))))
    strict = lambda s: tags([x for x in fired[s["id"]] if (x.get("rule_level") in ("medium", "high", "critical"))
                             and "detection.threat-hunting" not in (x.get("tags") or [])])
    res.append(report("Sigma, medium+ rules, no threat-hunting", eval_sets(scen, strict)))
    os.makedirs(a.out, exist_ok=True)
    write_csv(os.path.join(a.out, "baselines.csv"), res)
    json.dump({"scenarios": len(scen), "sigma_missing_or_no_detection": missing},
              open(os.path.join(a.out, "baselines_meta.json"), "w"), indent=1)
    for r in res:
        print(r)


def write_csv(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def raw_text_of(bench_raw, s):
    txt = []
    for d in s["dirs"]:
        for f in glob.glob(os.path.join(bench_raw, d, "*.json")):
            txt.append(open(f, encoding="utf-8", errors="replace").read())
    return norm("\n".join(txt).replace("\\\\", "\\"))


def llm(a):
    scen = {s["id"]: s for s in load_bench(a.bench)}
    r2 = {i: norm(open(os.path.join(a.bench, "r2", i + ".txt"), encoding="utf-8").read()) for i in scen}
    r2_ids = {i: set(CITE.findall(open(os.path.join(a.bench, "r2", i + ".txt"), encoding="utf-8").read())) for i in scen}
    raw_cache = {}
    groups = collections.defaultdict(list)
    for f in glob.glob(os.path.join(a.runs, "*", "run*", "P*", "*.json")):
        d = json.load(open(f))
        groups[(d["model"], d["run"], d["prompt"])].append(d)
    tech_rows, ioc_rows, flagged = [], [], []
    for (model, run, prompt), items in sorted(groups.items()):
        items = [d for d in items if d["id"] in scen]
        rows, n_ioc, n_bad, n_bad_raw, sum_bad, cites, bad_cites, verdict_mal = [], 0, 0, 0, 0, 0, 0, 0
        n_elided, runaway = 0, 0
        per_type = collections.Counter(); per_type_bad = collections.Counter()
        for d in items:
            s = scen[d["id"]]
            text = d["summary"]
            runaway += int(d.get("done_reason") == "length")
            pred = set(TECH.findall(text))
            gold = set(s["techniques"])
            rows.append({"id": s["id"], "sub": score(pred, gold), "tech": score(parents(pred), parents(gold))})
            found = set()
            for typ, rx in IOC.items():
                for m in rx.findall(text):
                    v = norm(m)
                    if typ == "file" and any(v in norm(x) for x in IOC["path"].findall(text)):
                        continue            # counted as a path already
                    found.add((typ, v))
            bad_here = 0
            for typ, v in found:
                n_ioc += 1; per_type[typ] += 1
                if ELLIPSIS.search(v):
                    n_elided += 1
                if not supported(v, r2[s["id"]]):
                    if s["id"] not in raw_cache:
                        raw_cache[s["id"]] = raw_text_of(a.raw, s)
                    in_raw = supported(v, raw_cache[s["id"]])
                    n_bad += 1; per_type_bad[typ] += 1; bad_here += 1
                    n_bad_raw += int(in_raw)
                    flagged.append({"model": model, "run": run, "prompt": prompt, "id": s["id"], "type": typ,
                                    "indicator": v, "in_raw_logs": int(in_raw)})
            sum_bad += int(bad_here > 0)
            cs = set(CITE.findall(text))
            cites += len(cs); bad_cites += len(cs - r2_ids[s["id"]])
            vm = re.search(r"verdict\W*\s*(malicious|benign|unclear)", text, re.I)
            verdict_mal += int(bool(vm) and vm.group(1).lower() == "malicious")
        rep = report(f"{model} {prompt} run{run}", rows)
        rep.update({"model": model, "prompt": prompt, "run": run})
        tech_rows.append(rep)
        ioc_rows.append({"model": model, "prompt": prompt, "run": run, "summaries": len(items),
                         "indicators": n_ioc, "unsupported": n_bad,
                         "EHR": round(n_bad / n_ioc, 4) if n_ioc else None,
                         "unsupported_but_in_raw_logs": n_bad_raw,
                         "summaries_with_unsupported": sum_bad,
                         "HI_entity": round(sum_bad / len(items), 4) if items else None,
                         "citations": cites, "dangling_citations": bad_cites,
                         "verdict_malicious": verdict_mal, "elided_indicators": n_elided,
                         "runaway_outputs": runaway,
                         **{f"n_{t}": per_type[t] for t in IOC}, **{f"bad_{t}": per_type_bad[t] for t in IOC},
                         "mean_input_tokens": round(sum(d.get("input_tokens") or 0 for d in items) / len(items)),
                         "mean_output_tokens": round(sum(d.get("output_tokens") or 0 for d in items) / len(items))})
    os.makedirs(a.out, exist_ok=True)
    write_csv(os.path.join(a.out, "llm_attack.csv"), tech_rows)
    write_csv(os.path.join(a.out, "llm_entities.csv"), ioc_rows)
    if flagged:
        write_csv(os.path.join(a.out, "flagged_indicators.csv"), flagged)
    for r in tech_rows: print(r)
    for r in ioc_rows: print(r)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["baselines", "llm"])
    ap.add_argument("--bench", default="bench")
    ap.add_argument("--sigma", default="sigma")
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--raw", default="raw")
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    baselines(a) if a.cmd == "baselines" else llm(a)
