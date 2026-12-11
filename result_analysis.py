"""Result charts for the MECS relation classifier, read from the saved metrics.

Writes two images next to this script:
  result_analysis.png          per-class precision / recall / F1
  overall_result_analysis.png  macro-averaged scores, all classes vs real-data classes

Every number comes from docs/previews/sliceD-metrics.json (written by the
training run), so a chart can never drift from the model it describes.

Why two "overall" groups: `contacted` and `transacted_with` exist only in the
synthetic template data, which the model separates perfectly (F1 = 1.00). Those
two classes lift the all-class average; the real-data-only average is the
honest estimate of performance on real text.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
METRICS = json.loads((HERE / "docs" / "previews" / "sliceD-metrics.json").read_text())
SYNTHETIC_ONLY = {"contacted", "transacted_with"}


def _label(relation: str) -> str:
    return relation.replace("_", " ").capitalize()


def per_class_chart() -> None:
    labels = METRICS["labels"]
    per = METRICS["per_relation"]
    p = [per[r]["precision"] * 100 for r in labels]
    r_ = [per[r]["recall"] * 100 for r in labels]
    f = [per[r]["f1"] * 100 for r in labels]
    x = np.arange(len(labels))
    w = 0.26
    fig, ax = plt.subplots(figsize=(11, 6))
    for offset, values, name in ((-w, p, "Precision"), (0, r_, "Recall"), (w, f, "F1-score")):
        bars = ax.bar(x + offset, values, w, label=name)
        ax.bar_label(bars, fmt="%.1f", fontsize=8, padding=2)
    ax.set_xticks(x)
    ax.set_xticklabels(
        [_label(r) + ("\n(synthetic only)" if r in SYNTHETIC_ONLY else "") for r in labels]
    )
    ax.set_ylim(0, 110)
    ax.set_ylabel("Score (%)")
    ax.set_title(
        f"Per-class results — relation classifier (test set, n = {METRICS['n_test']:,})"
    )
    ax.legend(loc="lower right")
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    fig.tight_layout()
    fig.savefig(HERE / "result_analysis.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def _macro(relations: list[str]) -> tuple[float, float, float]:
    per = METRICS["per_relation"]
    return tuple(  # type: ignore[return-value]
        float(np.mean([per[r][k] for r in relations])) * 100
        for k in ("precision", "recall", "f1")
    )


def overall_chart() -> None:
    labels = METRICS["labels"]
    cm = np.array(METRICS["confusion"])
    real = [r for r in labels if r not in SYNTHETIC_ONLY]
    idx = [labels.index(r) for r in real]
    all_scores = (*_macro(labels), np.trace(cm) / cm.sum() * 100)
    sub = cm[np.ix_(idx, idx)]
    real_scores = (*_macro(real), np.trace(sub) / cm[idx].sum() * 100)

    names = ["Macro precision", "Macro recall", "Macro F1", "Accuracy"]
    x = np.arange(len(names))
    w = 0.38
    fig, ax = plt.subplots(figsize=(10, 6))
    b1 = ax.bar(x - w / 2, all_scores, w, label="All 6 classes")
    b2 = ax.bar(x + w / 2, real_scores, w, label=f"Real-data classes only ({len(real)})")
    for bars in (b1, b2):
        ax.bar_label(bars, fmt="%.1f%%", fontsize=9, padding=2)
    ax.set_xticks(x)
    ax.set_xticklabels(names)
    ax.set_ylim(0, 105)  # full scale: a truncated axis exaggerates differences
    ax.set_ylabel("Score (%)")
    ax.set_title(
        "Overall performance — relation classifier\n"
        "Macro = unweighted mean over classes; macro F1 is the mean of per-class F1"
    )
    ax.legend(loc="lower right")
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    fig.tight_layout()
    fig.savefig(HERE / "overall_result_analysis.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    per_class_chart()
    overall_chart()
    print("wrote result_analysis.png and overall_result_analysis.png")
