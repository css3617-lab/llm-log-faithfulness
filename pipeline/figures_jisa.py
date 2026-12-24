"""CMES figures: Fig 1 measurement-model pipeline, Fig 2 sensitivity of HI to normalisation rules.
Outputs PNG (300 dpi, for the doc) and TIFF (600 dpi, RGB, for submission), 16.5 cm wide."""
import csv, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = sys.argv[1] if len(sys.argv) > 1 else "figures_cmes"
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": "Liberation Sans", "font.size": 8, "axes.linewidth": 0.6,
                     "svg.fonttype": "none", "mathtext.fontset": "custom", "mathtext.rm": "Liberation Sans", "mathtext.it": "Liberation Sans:italic", "mathtext.bf": "Liberation Sans:bold"})
INK, INK2, GRID = "#191919", "#666666", "#d9d9d9"
W = 16.5 / 2.54


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=300, facecolor="white")
    fig.savefig(os.path.join(OUT, name + ".tif"), dpi=600, facecolor="white",
                pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)


# ---------------- Figure 1 ----------------
def box(ax, x, y, w, h, title, body, fc="#ffffff", ec="#9c9c9c", bold=True, off=0.062):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.012",
                                fc=fc, ec=ec, lw=0.7))
    ax.text(x + w / 2, y + h - 0.022, title, ha="center", va="top", fontsize=8,
            fontweight="bold" if bold else "normal", color=INK)
    if body:
        ax.text(x + w / 2, y + h - off, body, ha="center", va="top", fontsize=7, color=INK2, linespacing=1.35)


def arrow(ax, x0, y0, x1, y1):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle="-|>", lw=0.7, color=INK2, mutation_scale=7, shrinkA=0, shrinkB=0))


def fig1():
    fig = plt.figure(figsize=(W, 3.55))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    blue_fc, blue_ec = "#eaf2fc", "#257de0"
    # column 1: inputs
    box(ax, 0.01, 0.70, 0.17, 0.25, "Event log E", "Windows host logs\n96 OTRF scenarios")
    box(ax, 0.01, 0.38, 0.17, 0.25, "Rendering R(E)", "35 fields, grouping,\n60,000-char budget,\nevent ids E0001...")
    box(ax, 0.01, 0.06, 0.17, 0.25, "Summary S", "$S = f_{\\theta}(\\pi, R(E))$\n3 models \u00d7 4 prompts")
    arrow(ax, 0.095, 0.70, 0.095, 0.63); arrow(ax, 0.095, 0.38, 0.095, 0.31)
    # column 2: extraction map
    box(ax, 0.22, 0.06, 0.15, 0.89, "Extraction \u03c7(S)", "", fc=blue_fc, ec=blue_ec)
    items = [("I(S)", "indicators"), ("T(S)", "technique ids"), ("C(S)", "event citations"),
             ("v(S)", "verdict"), ("\u03c4(S)", "termination")]
    for k, (a, b) in enumerate(items):
        y = 0.80 - k * 0.155
        ax.text(0.295, y, a, ha="center", va="center", fontsize=8, fontweight="bold", color=INK)
        ax.text(0.295, y - 0.045, b, ha="center", va="center", fontsize=7, color=INK2)
    arrow(ax, 0.18, 0.185, 0.22, 0.185)
    # column 3: checks
    checks = [("Support \u03c3(i, R(E))", "rules: case, hyphen, alias,\nellipsis; then raw log E"),
              ("Catalogue status, $i \\in G$", "current / deprecated / none;\nOTRF technique labels"),
              ("Citation in ids(R(E))", "dangling if absent"),
              ("Stopped at token limit", "runaway output")]
    ys = [0.74, 0.52, 0.31, 0.09]
    src = [0.80, 0.645, 0.49, 0.18]
    for (t, b), y, s in zip(checks, ys, src):
        box(ax, 0.42, y, 0.22, 0.19, t, b)
        arrow(ax, 0.37, s, 0.42, y + 0.095)
    # column 4: estimators
    est = [("RQ1\nFabrication", "EHR, HI"), ("RQ2\nTechnique mapping", "P, R, F1,\nhit rate"),
           ("RQ3\nOutput integrity", "runaway, invalid ids,\ndangling share")]
    ye = [0.70, 0.40, 0.10]
    for (t, b), y in zip(est, ye):
        box(ax, 0.665, y, 0.17, 0.22, t, b, off=0.105)
    arrow(ax, 0.64, 0.835, 0.665, 0.81); arrow(ax, 0.64, 0.615, 0.665, 0.51)
    arrow(ax, 0.64, 0.40, 0.665, 0.25); arrow(ax, 0.64, 0.185, 0.665, 0.19)
    # column 5: statistical models
    box(ax, 0.865, 0.06, 0.125, 0.89, "Statistical\nmodels", "", fc=blue_fc, ec=blue_ec)
    sm = ["Bootstrap\nintervals", "Sensitivity\n$\\nu_{-\\omega}$", "Logistic\nregression", "Paired tests\n(Holm)", "Seed\nagreement"]
    for k, t in enumerate(sm):
        ax.text(0.9275, 0.76 - k * 0.15, t, ha="center", va="center", fontsize=7, color=INK, linespacing=1.3)
    for y in (0.81, 0.51, 0.21):
        arrow(ax, 0.835, y, 0.865, y)
    save(fig, "Figure1")


# ---------------- Figure 2 ----------------
def fig2(ablation_csv):
    rows = [r for r in csv.DictReader(open(ablation_csv)) if r["model"].startswith("gpt")]
    variants = [("full", "Full operator"), ("no_hyphen_rule", "Without hyphen rule"),
                ("no_ellipsis_rule", "Without ellipsis rule"), ("no_alias_rule", "Without alias rule"),
                ("lowercase_only", "Lower-casing only")]
    colors = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
    prompts = ["P0", "P1", "P2", "P3"]
    names = {"P0": "P0 Plain", "P1": "P1 Structured", "P2": "P2 Evidence-grounded", "P3": "P3 With detection hints"}
    val = {(r["variant"], r["prompt"]): 100 * float(r["HI"]) for r in rows}
    fig, ax = plt.subplots(figsize=(W, 3.0))
    fig.subplots_adjust(left=0.07, right=0.99, top=0.86, bottom=0.12)
    bw, gap = 0.15, 0.012
    for j, (v, lab) in enumerate(variants):
        xs = [i + (j - 2) * (bw + gap) for i in range(len(prompts))]
        hs = [val[(v, p)] for p in prompts]
        ax.bar(xs, hs, width=bw, color=colors[j], label=lab, zorder=3, linewidth=0)
        for x, h in zip(xs, hs):
            ax.text(x, h + 0.9, f"{h:.1f}", ha="center", va="bottom", fontsize=6.5, color=INK)
    ax.set_xticks(range(len(prompts)), [names[p] for p in prompts], color=INK)
    ax.set_ylabel("Summaries with an unsupported indicator (%)", color=INK)
    ax.set_ylim(0, 70); ax.set_yticks(range(0, 71, 10))
    ax.yaxis.grid(True, color=GRID, lw=0.5, zorder=0); ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(INK2); ax.tick_params(axis="y", length=0, colors=INK2)
    ax.tick_params(axis="x", length=0)
    ax.legend(ncol=5, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), fontsize=7,
              handlelength=1.0, handleheight=0.8, columnspacing=1.2)
    save(fig, "Figure2")


if __name__ == "__main__":
    fig1()
    fig2(sys.argv[2] if len(sys.argv) > 2 else "results_cmes/ablation.csv")


# ---------------- JISA figures 2 and 3 ----------------
MODELS = [("gpt-oss:20b", "gpt-oss-20b"), ("llama3.1:8b", "Llama 3.1 8B"), ("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite")]
MCOL = {"gpt-oss:20b": "#257de0", "llama3.1:8b": "#f47230", "gemini-3.5-flash-lite": "#00b894"}


def fig2_jisa(ablation_csv):
    rows = list(csv.DictReader(open(ablation_csv)))
    val = {(r["model"], r["prompt"], r["variant"]): 100 * float(r["HI"]) for r in rows}
    variants = [("full", "Full rule set", "o", "#257de0", 34), ("no_hyphen_rule", "Without hyphen rule", "^", "#00b894", 22),
                ("no_ellipsis_rule", "Without ellipsis rule", "s", "#f2a600", 20),
                ("no_alias_rule", "Without alias rule", "D", "#ee7fac", 18), ("lowercase_only", "Lower-casing only", "o", "#f47230", 34)]
    fig, ax = plt.subplots(figsize=(W, 4.1))
    fig.subplots_adjust(left=0.27, right=0.98, top=0.88, bottom=0.11)
    y, ticks, labels = 0, [], []
    for gi, (m, mname) in enumerate(MODELS):
        for p in ["P0", "P1", "P2", "P3"]:
            lo, hi = val[(m, p, "full")], val[(m, p, "lowercase_only")]
            ax.plot([lo, hi], [y, y], color="#c8c8c8", lw=1.2, zorder=1)
            for v, lab, mk, col, sz in variants:
                ax.scatter(val[(m, p, v)], y, marker=mk, s=sz, color=col, zorder={"full": 4, "lowercase_only": 3}.get(v, 2),
                           edgecolors="white", linewidths=0.6, label=lab if (gi == 0 and p == "P0") else None)
            ticks.append(y); labels.append(f"{mname}  {p}")
            y -= 1
        y -= 0.6
    ax.set_yticks(ticks, labels, fontsize=7, color=INK)
    ax.set_xlabel("Summaries with an unsupported indicator (%)", color=INK)
    ax.set_xlim(0, 70); ax.set_xticks(range(0, 71, 10))
    ax.xaxis.grid(True, color=GRID, lw=0.5, zorder=0); ax.set_axisbelow(True)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(INK2); ax.tick_params(axis="y", length=0); ax.tick_params(axis="x", colors=INK2)
    ax.legend(ncol=5, frameon=False, loc="lower center", bbox_to_anchor=(0.38, 1.0), fontsize=7, handletextpad=0.3,
              columnspacing=1.0)
    save(fig, "Figure2")


def fig3_jisa(per_summary_csv):
    rows = [r for r in csv.DictReader(open(per_summary_csv)) if r["run"] == "1"]
    fig, ax = plt.subplots(figsize=(W, 3.4))
    fig.subplots_adjust(left=0.09, right=0.98, top=0.86, bottom=0.14)
    ax.axhline(71.9, color=INK2, lw=0.8, ls=(0, (4, 3)), zorder=1)
    ax.text(44.6, 72.8, "Sigma, all fired rules (71.9%)", ha="right", va="bottom", fontsize=6.5, color=INK2)
    ax.axhline(65.6, color=INK2, lw=0.8, ls=(0, (1, 2)), zorder=1)
    ax.text(44.6, 64.6, "Sigma, medium+ rules (65.6%)", ha="right", va="top", fontsize=6.5, color=INK2)
    for m, mname in MODELS:
        xs, ys = [], []
        for p in ["P0", "P1", "P2", "P3"]:
            rs = [r for r in rows if r["model"] == m and r["prompt"] == p]
            x = 100 * sum(int(r["any_unsup"]) for r in rs) / len(rs)
            yv = 100 * sum(int(r["tech_hit"]) for r in rs) / len(rs)
            xs.append(x); ys.append(yv)
            off = (-15, -9) if (m.startswith("gemini") and p == "P0") else (5, -2)
            ax.annotate(p, (x, yv), xytext=off, textcoords="offset points", fontsize=7, color=INK)
        ax.scatter(xs, ys, s=40, color=MCOL[m], edgecolors="white", linewidths=0.8, zorder=3, label=mname)
    ax.set_xlabel("Summaries with an unsupported indicator (%)", color=INK)
    ax.set_ylabel("Scenarios with the labelled\ntechnique predicted (%)", color=INK)
    ax.set_xlim(0, 45); ax.set_ylim(0, 80)
    ax.grid(True, color=GRID, lw=0.5, zorder=0); ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(colors=INK2)
    ax.legend(ncol=3, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), fontsize=7)
    save(fig, "Figure3")
