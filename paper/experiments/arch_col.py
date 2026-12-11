import sys
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"]})
OUT = Path(sys.argv[1])
fig, ax = plt.subplots(figsize=(3.5, 3.85)); ax.set_xlim(0, 100); ax.set_ylim(0, 110); ax.axis("off")
rows = [("1  Evidence ingestion", "TXT, PDF, DOCX, CSV, JSON, images (OCR); SHA-256\nfingerprint, duplicate rejection, audit log"),
        ("2  Entity extraction", "spaCy NER, span trimming, role/title rules,\ncase-wide alias reconciliation and propagation"),
        ("3  Relationship engine", "rule, co-occurrence (PMI), embedding similarity,\ncalibrated classifier, graph inference; noisy-OR fusion"),
        ("4  Knowledge graph and timeline", "typed, weighted edges; dated events with context"),
        ("5  Conclusion engine", "five cited signals, ranked persons, confidence (%)")]
h, gap, top = 16.0, 3.6, 109.0
for i, (title, body) in enumerate(rows):
    y = top - (i + 1) * h - i * gap
    ax.add_patch(FancyBboxPatch((1, y), 98, h, boxstyle="round,pad=0.25,rounding_size=1.2",
                                fc="#e3edf9" if i == 2 else "#f0efec", ec="#52514e", lw=0.6))
    ax.text(4, y + h - 2.6, title, ha="left", va="top", fontsize=7.6, fontweight="bold")
    ax.text(4, y + h - 7.0, body, ha="left", va="top", fontsize=6.4, color="#33322f", linespacing=1.2)
    if i < len(rows) - 1:
        ax.add_patch(FancyArrowPatch((50, y - 0.2), (50, y - gap + 0.2), arrowstyle="-|>", mutation_scale=7, lw=0.7, color="#33322f"))
yb = top - 5 * h - 4 * gap - 3.5 - 10.5
ax.add_patch(FancyBboxPatch((1, yb), 98, 10.5, boxstyle="round,pad=0.25,rounding_size=1.2", fc="white", ec="#9a9893", lw=0.6, ls="--"))
ax.text(50, yb + 7.4, "Provenance: every entity, edge, event and finding keeps", ha="center", va="center", fontsize=6.6, fontweight="bold")
ax.text(50, yb + 3.4, "its source sentence and file  ·  fully offline  ·  SQLite", ha="center", va="center", fontsize=6.6, fontweight="bold")
fig.savefig(OUT / "fig_arch_col.png", dpi=600, bbox_inches="tight", pad_inches=0.02); print("ok")
