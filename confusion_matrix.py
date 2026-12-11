"""Confusion matrices for the MECS relation classifier, read from saved metrics.

Writes two images next to this script:
  confusion_matrix.png          raw counts
  overall_confusion_matrix.png  row-normalised (% of each actual class)

Numbers come from docs/previews/sliceD-metrics.json, so the images always match
the model. Cell text switches to white on dark cells so every value is legible.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
METRICS = json.loads((HERE / "docs" / "previews" / "sliceD-metrics.json").read_text())


def _draw(values: np.ndarray, fmt: str, vmax: float, cbar_label: str, title: str,
          out: str) -> None:
    labels = [r.replace("_", " ").capitalize() for r in METRICS["labels"]]
    fig, ax = plt.subplots(figsize=(9.5, 7.5))
    im = ax.imshow(values, cmap="Blues", vmin=0, vmax=vmax)
    for i in range(len(labels)):
        for j in range(len(labels)):
            v = values[i, j]
            ax.text(j, i, fmt.format(v), ha="center", va="center", fontsize=10,
                    color="white" if v > vmax * 0.55 else "black")
    ax.set_xticks(np.arange(len(labels)))
    ax.set_yticks(np.arange(len(labels)))
    ax.set_xticklabels(labels, rotation=25, ha="right")
    ax.set_yticklabels(labels)
    ax.set_xlabel("Predicted relationship")
    ax.set_ylabel("Actual relationship")
    ax.set_title(title, fontsize=13, pad=14)
    fig.colorbar(im, ax=ax).set_label(cbar_label)
    fig.tight_layout()
    fig.savefig(HERE / out, dpi=300, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    cm = np.array(METRICS["confusion"], dtype=float)
    n = int(METRICS["n_test"])
    _draw(cm, "{:,.0f}", cm.max(), "Number of test samples",
          f"Confusion matrix — relation classifier (test set, n = {n:,})",
          "confusion_matrix.png")
    pct = cm / cm.sum(axis=1, keepdims=True) * 100
    _draw(pct, "{:.1f}%", 100, "Percentage of actual class (%)",
          f"Confusion matrix, row-normalised (test set, n = {n:,})",
          "overall_confusion_matrix.png")
    print("wrote confusion_matrix.png and overall_confusion_matrix.png")
