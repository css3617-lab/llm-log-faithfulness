"""technique-level paired tests from per_summary.csv (same procedure as model_analysis.paired)"""
import csv, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_analysis as A
rows = list(csv.DictReader(open(sys.argv[1])))
for r in rows:
    for k in ("run", "sub_tp", "sub_fp", "sub_fn", "tech_tp", "tech_fp", "tech_fn", "sub_hit", "tech_hit", "any_unsup"):
        r[k] = int(r[k])
    # reuse the sub-technique code path on technique-level fields
    r["sub_tp"], r["sub_fp"], r["sub_fn"], r["sub_hit"] = r["tech_tp"], r["tech_fp"], r["tech_fn"], r["tech_hit"]
A.write(sys.argv[2], A.paired(rows))
