"""Revised CMES figures (validation added to Fig 1, both models in Fig 2).
CMES figures: Fig 1 measurement-model pipeline, Fig 2 sensitivity of HI to normalisation rules.
Outputs PNG (300 dpi, for the doc) and TIFF (600 dpi, RGB, for submission), 16.5 cm wide."""
import csv, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = sys.argv[1] if len(sys.argv) > 1 else "figures_rev"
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
    H = 1.17
    fig = plt.figure(figsize=(W, 3.55 * H))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 1); ax.set_ylim(0, H); ax.axis("off")
    blue_fc, blue_ec = "#eaf2fc", "#257de0"
    grn_fc, grn_ec = "#e9f7f1", "#1a9e6e"
    box(ax, 0.01, 0.70, 0.17, 0.25, "Event log E", "Windows host logs\n96 OTRF scenarios")
    box(ax, 0.01, 0.38, 0.17, 0.25, "Rendering R(E)", "35 fields, grouping,\n60,000-char budget,\nevent ids E0001...")
    box(ax, 0.01, 0.06, 0.17, 0.25, "Summary S", "$S = f_{\\theta}(\\pi, R(E))$\n3 models, 7 prompts")
    arrow(ax, 0.095, 0.70, 0.095, 0.63); arrow(ax, 0.095, 0.38, 0.095, 0.31)
    box(ax, 0.22, 0.06, 0.15, 0.89, "Extraction \u03c7(S)", "", fc=blue_fc, ec=blue_ec)
    items = [("I(S)", "indicators"), ("T(S)", "technique ids"), ("C(S)", "event citations"),
             ("v(S)", "verdict"), ("\u03c4(S)", "termination")]
    for k, (a_, b_) in enumerate(items):
        y = 0.80 - k * 0.155
        ax.text(0.295, y, a_, ha="center", va="center", fontsize=8, fontweight="bold", color=INK)
        ax.text(0.295, y - 0.045, b_, ha="center", va="center", fontsize=7, color=INK2)
    arrow(ax, 0.18, 0.185, 0.22, 0.185)
    checks = [("Support \u03c3(i, R(E))", "normalisation \u03bd: case, hyphen,\nalias, ellipsis; raw log E"),
              ("Catalogue status, $i \\in G$", "current / deprecated / none;\nOTRF technique labels"),
              ("Citation in ids(R(E))", "dangling if absent"),
              ("Stopped at token limit", "runaway output")]
    ys = [0.74, 0.52, 0.31, 0.09]
    src = [0.80, 0.645, 0.49, 0.18]
    for (t, b_), y, s_ in zip(checks, ys, src):
        box(ax, 0.42, y, 0.22, 0.19, t, b_)
        arrow(ax, 0.37, s_, 0.42, y + 0.095)
    box(ax, 0.22, 0.99, 0.615, 0.155, "Validation of the support decision (RQ1)",
        "adjudicated stratified sample  \u00b7  reference checker \u03c3$_{ref}$ (token boundaries, one event line)\n"
        "LLM judge (cross-model)  \u00b7  rule ablation \u03bd$_{-\\omega}$ and notation of each model",
        fc=grn_fc, ec=grn_ec, off=0.075)
    arrow(ax, 0.53, 0.99, 0.53, 0.93)
    est = [("RQ2\nFabrication", "EHR, HI"), ("RQ3\nTechnique mapping", "P, R, F1,\nhit rate"),
           ("RQ4\nIntegrity, stability", "runaway, invalid ids,\ndangling, agreement")]
    ye = [0.70, 0.40, 0.10]
    for (t, b_), y in zip(est, ye):
        box(ax, 0.665, y, 0.17, 0.22, t, b_, off=0.105)
    arrow(ax, 0.64, 0.835, 0.665, 0.81); arrow(ax, 0.64, 0.615, 0.665, 0.51)
    arrow(ax, 0.64, 0.40, 0.665, 0.25); arrow(ax, 0.64, 0.185, 0.665, 0.19)
    box(ax, 0.865, 0.06, 0.125, 0.89, "Statistical\nmodels", "", fc=blue_fc, ec=blue_ec)
    sm = ["Bootstrap\nintervals", "Sensitivity\n$\\nu_{-\\omega}$", "Indicator-level\nregression", "Paired tests\n(Holm)", "Run-to-run\nagreement"]
    for k, t in enumerate(sm):
        ax.text(0.9275, 0.76 - k * 0.15, t, ha="center", va="center", fontsize=7, color=INK, linespacing=1.3)
    for y in (0.81, 0.51, 0.21):
        arrow(ax, 0.835, y, 0.865, y)
    save(fig, "Figure1")


# ---------------- Figure 2 ----------------
def fig2(sens_csv):
    rows = [r for r in csv.DictReader(open(sens_csv)) if r["half"] == "all"]
    variants = [("full", "Full operator"), ("no_hyphen_rule", "Without hyphen rule"),
                ("no_ellipsis_rule", "Without ellipsis rule"), ("no_alias_rule", "Without alias rule"),
                ("lowercase_only", "Lower-casing only")]
    colors = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
    prompts = sorted({r["prompt"] for r in rows}, key=lambda p: p[:2])
    lab = lambda p: {"P0": "P0 Plain", "P1": "P1 Structured", "P2": "P2 Grounded", "P3": "P3 Hints"}[p[:2]]
    allm = (("gpt-oss:20b", "gpt-oss-20b"), ("llama3.1:8b", "Llama 3.1 8B"), ("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite"))
    ms = [m for m in allm if any(r["model"] == m[0] for r in rows)]
    fig, axes = plt.subplots(1, len(ms), figsize=(W, 3.0), sharey=True)
    fig.subplots_adjust(left=0.065, right=0.995, top=0.80, bottom=0.14, wspace=0.05)
    for ax, (mk, title) in zip(axes, ms):
        val = {(r["variant"], r["prompt"]): 100 * float(r["HI"]) for r in rows if r["model"] == mk}
        bw, gap = 0.15, 0.01
        for j, (v, l) in enumerate(variants):
            xs = [i + (j - 2) * (bw + gap) for i in range(len(prompts))]
            hs = [val[(v, p)] for p in prompts]
            ax.bar(xs, hs, width=bw, color=colors[j], label=l, zorder=3, linewidth=0)
            for x, h in zip(xs, hs):
                ax.text(x, h + 0.8, f"{h:.0f}", ha="center", va="bottom", fontsize=5.5 if len(ms) < 3 else 4.5, color=INK)
        ax.set_xticks(range(len(prompts)), [lab(p).replace(" ", "\n", 1) for p in prompts], color=INK, fontsize=7)
        ax.set_title(title, fontsize=8, color=INK, pad=3)
        ax.set_ylim(0, 75); ax.set_yticks(range(0, 71, 10))
        ax.yaxis.grid(True, color=GRID, lw=0.5, zorder=0); ax.set_axisbelow(True)
        for s_ in ("top", "right", "left"):
            ax.spines[s_].set_visible(False)
        ax.spines["bottom"].set_color(INK2); ax.tick_params(axis="y", length=0, colors=INK2)
        ax.tick_params(axis="x", length=0)
    axes[0].set_ylabel("Summaries with an unsupported indicator (%)", color=INK)
    axes[0].legend(ncol=5, frameon=False, loc="lower center", bbox_to_anchor=(len(ms) / 2 + 0.05 * (len(ms) - 1) / 2, 1.08), fontsize=7,
                   handlelength=1.0, handleheight=0.8, columnspacing=1.2)
    save(fig, "Figure2")


if __name__ == "__main__":
    fig1()
    fig2(sys.argv[2] if len(sys.argv) > 2 else "results_rev/orig_sensitivity.csv")
