from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.svm import LinearSVC

from mecs.application.ports import Embedder
from mecs.ml.dataset import RelationExample
from mecs.ml.features import RelationFeaturizer

_LOGREG_GRID = [{"C": 0.5}, {"C": 1.0}, {"C": 4.0}]
_SVC_GRID = [{"C": 0.5}, {"C": 1.0}]


def _make_logreg(params: dict[str, Any], seed: int) -> LogisticRegression:
    return LogisticRegression(
        solver="saga", max_iter=3000, class_weight="balanced",
        random_state=seed, **params,
    )


def _make_svc(params: dict[str, Any], seed: int) -> CalibratedClassifierCV:
    return CalibratedClassifierCV(
        LinearSVC(class_weight="balanced", random_state=seed, **params), cv=3
    )


class RelationClassifier:
    def __init__(
        self,
        clf: Any,
        relations: list[str],
        embedder: Embedder,
        featurizer: RelationFeaturizer,
        chosen: dict[str, Any],
    ) -> None:
        self._clf = clf
        self._relations = relations
        self._feat = featurizer
        self.chosen = chosen

    @classmethod
    def train(
        cls,
        examples: list[RelationExample],
        embedder: Embedder,
        seed: int = 42,
        val: list[RelationExample] | None = None,
    ) -> RelationClassifier:
        feat = RelationFeaturizer(embedder)
        x = feat.fit_transform(examples)
        y = [ex.relation for ex in examples]
        if val is None:
            clf = _make_logreg({"C": 1.0}, seed)
            clf.fit(x, y)
            chosen: dict[str, Any] = {
                "model": "logreg", "params": {"C": 1.0}, "val_macro_f1": None,
            }
            return cls(clf, list(clf.classes_), embedder, feat, chosen)

        x_val = feat.transform_many(val)
        y_val = [ex.relation for ex in val]
        candidates: list[tuple[str, dict[str, Any], Any]] = [
            *[("logreg", p, _make_logreg(p, seed)) for p in _LOGREG_GRID],
            *[("linear_svc", p, _make_svc(p, seed)) for p in _SVC_GRID],
        ]
        best: tuple[float, str, dict[str, Any], Any] | None = None
        for name, params, candidate in candidates:
            candidate.fit(x, y)
            score = float(
                f1_score(y_val, candidate.predict(x_val), average="macro", zero_division=0)
            )
            print(f"  candidate {name} {params}: val macro F1 = {score:.4f}")
            if best is None or score > best[0]:
                best = (score, name, params, candidate)
        assert best is not None
        score, name, params, winner = best
        chosen = {"model": name, "params": params, "val_macro_f1": score}
        return cls(winner, list(winner.classes_), embedder, feat, chosen)

    @property
    def relations(self) -> list[str]:
        return self._relations

    def predict(self, text: str, subject: str, obj: str) -> tuple[str, float]:
        vec = self._feat.transform_one(text, subject, obj)
        probs = self._clf.predict_proba(vec)[0]
        idx = int(probs.argmax())
        return str(self._clf.classes_[idx]), float(probs[idx])

    def _coef_matrix(self) -> Any | None:
        if hasattr(self._clf, "coef_"):
            return self._clf.coef_
        if hasattr(self._clf, "calibrated_classifiers_"):
            stacks = [c.estimator.coef_ for c in self._clf.calibrated_classifiers_]
            return np.mean(stacks, axis=0)
        return None

    def top_features(self, text: str, subject: str, obj: str, k: int = 3) -> list[str]:
        coefs = self._coef_matrix()
        if coefs is None:
            return []
        vec = self._feat.transform_one(text, subject, obj).toarray()[0]
        names = self._feat.feature_names_surface()
        surface_start = len(vec) - len(names)
        relation, _ = self.predict(text, subject, obj)
        class_idx = list(self._clf.classes_).index(relation)
        row = coefs[class_idx] if coefs.shape[0] > 1 else coefs[0]
        scored: list[tuple[float, str]] = []
        for j, name in enumerate(names):
            value = vec[surface_start + j]
            if value:
                scored.append((float(row[surface_start + j]) * value, name))
        scored.sort(reverse=True)
        return [name for _c, name in scored[:k]]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "clf": self._clf,
                "relations": self._relations,
                "vectorizers": self._feat.vectorizer_state(),
                "chosen": self.chosen,
            },
            path,
        )

    @classmethod
    def load(cls, path: Path, embedder: Embedder) -> RelationClassifier:
        data = joblib.load(path)
        feat = RelationFeaturizer(embedder)
        if "vectorizers" in data:
            feat.restore_vectorizer_state(data["vectorizers"])
        chosen = data.get("chosen", {"model": "logreg", "params": {}, "val_macro_f1": None})
        return cls(data["clf"], data["relations"], embedder, feat, chosen)
