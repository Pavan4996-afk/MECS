import json, sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = Path(sys.argv[1]); M = json.loads(Path("docs/previews/sliceD-metrics.json").read_text())
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
                     "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7,
                     "axes.edgecolor": "#52514e", "axes.linewidth": 0.6, "text.color": "#0b0b0b",
                     "axes.labelcolor": "#0b0b0b", "xtick.color": "#52514e", "ytick.color": "#52514e"})
NAMES = {"associated_with": "Associated\nwith", "contacted": "Contacted*", "employed_by": "Employed\nby",
         "located_at": "Located\nat", "no_relation": "No\nrelation", "transacted_with": "Transacted\nwith*"}

# ---- Fig: per-class precision / recall / F1 --------------------------------------
labels = M["labels"]; per = M["per_relation"]
x = np.arange(len(labels)); w = 0.26
fig, ax = plt.subplots(figsize=(3.5, 2.25))
series = [("Precision", "precision", "#2a78d6", ""), ("Recall", "recall", "#eb6834", "////"),
          ("F1", "f1", "#1baf7a", "....")]
for i, (name, key, color, hatch) in enumerate(series):
    vals = [per[r][key] * 100 for r in labels]
    bars = ax.bar(x + (i - 1) * w, vals, w - 0.03, label=name, color=color, hatch=hatch,
                  edgecolor="white", linewidth=0.4)
    for b, v in zip(bars, vals):
        if v < 99.95:
            ax.text(b.get_x() + b.get_width() / 2, v + 1.2, f"{v:.0f}", ha="center", va="bottom", fontsize=5.5, color="#52514e")
ax.set_xticks(x); ax.set_xticklabels([NAMES[l] for l in labels], fontsize=6.5)
ax.set_ylim(0, 112); ax.set_ylabel("Score (%)"); ax.set_yticks([0, 25, 50, 75, 100])
ax.grid(axis="y", color="#e6e5e1", linewidth=0.5); ax.set_axisbelow(True)
for s in ("top", "right"): ax.spines[s].set_visible(False)
ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.13), frameon=False, handlelength=1.2)
fig.tight_layout(pad=0.3); fig.savefig(OUT / "fig_perclass.png", dpi=600); plt.close(fig)

# ---- Fig: row-normalised confusion matrix ------------------------------------------
cm = np.array(M["confusion"], dtype=float); pct = cm / cm.sum(1, keepdims=True) * 100
short = ["Assoc.", "Contact.*", "Employ.", "Located", "No rel.", "Transact.*"]
from matplotlib.colors import LinearSegmentedColormap
cmap = LinearSegmentedColormap.from_list("blue", ["#fcfcfb", "#cde2fb", "#86b6ef", "#2a78d6", "#184f95", "#0d366b"])
fig, ax = plt.subplots(figsize=(3.5, 3.0))
im = ax.imshow(pct, cmap=cmap, vmin=0, vmax=100)
for i in range(6):
    for j in range(6):
        v = pct[i, j]; ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=6.5,
                                color="white" if v > 55 else "#0b0b0b")
ax.set_xticks(range(6)); ax.set_yticks(range(6))
ax.set_xticklabels(short, rotation=35, ha="right"); ax.set_yticklabels(short)
ax.set_xlabel("Predicted relation"); ax.set_ylabel("Actual relation")
cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.03); cb.set_label("% of actual class"); cb.ax.tick_params(labelsize=6)
fig.savefig(OUT / "fig_confusion.png", dpi=600, bbox_inches="tight", pad_inches=0.03); plt.close(fig)

# ---- Fig: architecture -------------------------------------------------------------
fig, ax = plt.subplots(figsize=(7.16, 2.35)); ax.set_xlim(0, 100); ax.set_ylim(0, 30); ax.axis("off")
def box(x, y, w, h, title, body, fill="#f0efec"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=0.8",
                                fc=fill, ec="#52514e", lw=0.7))
    ax.text(x + w / 2, y + h - 1.2, title, ha="center", va="top", fontsize=7.2, fontweight="bold", linespacing=1.15)
    ax.text(x + w / 2, y + h - 7.4, body, ha="center", va="top", fontsize=6.1, color="#33322f", linespacing=1.3)
def arrow(x1, y1, x2, y2):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=8, lw=0.8, color="#33322f"))
H = 17.5; Y = 11.5
specs = [(0.5, 16, "1  Evidence\ningestion", "TXT · PDF · DOCX\nCSV · JSON · images\n(OCR), SHA-256,\naudit log"),
         (19.5, 16, "2  Entity\nextraction", "spaCy NER, span\ntrimming, role and\ntitle rules, case-wide\nreconciliation"),
         (38.5, 23, "3  Relationship\nengine", "rule · co-occurrence (PMI)\nembedding similarity\ncalibrated classifier\ngraph inference → noisy-OR"),
         (64.5, 16, "4  Graph and\ntimeline", "knowledge graph,\ndated events with\nsurrounding context"),
         (83.5, 16, "5  Conclusion\nengine", "five cited signals,\nranked persons,\nconfidence (%)")]
for i, (x, w, t, b) in enumerate(specs):
    box(x, Y, w, H, t, b, fill="#e3edf9" if i == 2 else "#f0efec")
for (x1, w1, *_), (x2, *_) in zip(specs, specs[1:]):
    arrow(x1 + w1 + 0.4, Y + H / 2, x2 - 0.4, Y + H / 2)
ax.add_patch(FancyBboxPatch((0.5, 0.6), 99, 7.6, boxstyle="round,pad=0.3,rounding_size=0.8", fc="white", ec="#9a9893", lw=0.6, ls="--"))
ax.text(50, 6.0, "Provenance layer — every entity, edge, timeline event and finding keeps the sentence and file it came from",
        ha="center", va="center", fontsize=6.8, fontweight="bold")
ax.text(50, 2.6, "Desktop UI (PyQt6) · reports in Markdown, HTML, PDF, CSV and JSON · fully offline · SQLite storage",
        ha="center", va="center", fontsize=6.2, color="#33322f")
fig.savefig(OUT / "fig_architecture.png", dpi=600, bbox_inches="tight", pad_inches=0.03); plt.close(fig)
print("ok")
