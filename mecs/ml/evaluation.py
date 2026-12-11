from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)

from mecs.ml.dataset import RelationExample

if TYPE_CHECKING:
    from mecs.ml.classifier import RelationClassifier


def evaluate(classifier: RelationClassifier, test: list[RelationExample]) -> dict[str, Any]:
    labels = classifier.relations
    y_true = [ex.relation for ex in test]
    y_pred = [classifier.predict(ex.text, ex.subject, ex.object)[0] for ex in test]

    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, zero_division=0
    )
    per_relation = {
        rel: {
            "precision": round(float(precision[i]), 4),
            "recall": round(float(recall[i]), 4),
            "f1": round(float(f1[i]), 4),
            "support": int(support[i]),
        }
        for i, rel in enumerate(labels)
    }
    return {
        "n_test": len(test),
        "labels": labels,
        "per_relation": per_relation,
        "macro_f1": round(float(f1_score(y_true, y_pred, labels=labels, average="macro",
                                         zero_division=0)), 4),
        "micro_f1": round(float(f1_score(y_true, y_pred, labels=labels, average="micro",
                                         zero_division=0)), 4),
        "confusion": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
    }
