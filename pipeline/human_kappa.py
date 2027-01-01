"""Agreement of two human raters with each other and with the AI-assisted adjudication.
usage: python3 pipeline/human_kappa.py human_rating/rating_sheet_rater_A.xlsx human_rating/rating_sheet_rater_B.xlsx"""
import sys
import pandas as pd

MAP = {"Supported": "SUP", "Near miss": "NEAR", "Fabricated": "FAB", "Non-claim": "NONCLAIM"}


def kappa(a, b):
    cats = sorted(set(a) | set(b)); n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((list(a).count(c) / n) * (list(b).count(c) / n) for c in cats)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


ra = pd.read_excel(sys.argv[1]).set_index("item")["label"].map(MAP)
rb = pd.read_excel(sys.argv[2]).set_index("item")["label"].map(MAP)
ai = pd.read_csv("results_rev/adjudication.csv").set_index("key")["label"]
k = ra.dropna().index.intersection(rb.dropna().index)
print("items rated by both:", len(k))
two = lambda s: s.isin(["FAB", "NEAR"]).map({True: "UNSUP", False: "SUP"})
for name, x, y in (("A vs B", ra[k], rb[k]), ("A vs AI", ra[k], ai[k]), ("B vs AI", rb[k], ai[k])):
    print(f"{name}: four classes kappa {kappa(x, y):.3f}, agreement {(x == y).mean():.3f}; "
          f"supported/unsupported kappa {kappa(two(x), two(y)):.3f}")
