from pathlib import Path

from mecs.ml.classifier import RelationClassifier
from mecs.ml.dataset import generate_synthetic, split_dataset
from mecs.ml.evaluation import evaluate


class FakeEmbedder:
    """Zero embeddings — the trigger/surface features carry the signal."""

    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def _trained():
    examples = generate_synthetic(360, seed=3)
    train, _val, test = split_dataset(examples, seed=3)
    clf = RelationClassifier.train(train, FakeEmbedder(), seed=3)
    return clf, test


def test_classifier_trains_and_scores_above_floor():
    clf, test = _trained()
    metrics = evaluate(clf, test)
    assert metrics["macro_f1"] >= 0.6
    assert "employed_by" in metrics["per_relation"]


def test_predicts_employed_by():
    clf, _ = _trained()
    relation, prob = clf.predict(
        "Reyes is a director at Vantage Holdings.", "Reyes", "Vantage Holdings"
    )
    assert relation == "employed_by"
    assert 0.0 <= prob <= 1.0


def test_top_features_are_interpretable():
    clf, _ = _trained()
    feats = clf.top_features(
        "Reyes is a director at Vantage Holdings.", "Reyes", "Vantage Holdings"
    )
    assert any("director at" in f for f in feats)


def test_save_load_roundtrip(tmp_path: Path):
    clf, _ = _trained()
    path = tmp_path / "model.joblib"
    clf.save(path)
    loaded = RelationClassifier.load(path, FakeEmbedder())
    assert loaded.predict("Reyes wired funds to Arden LLC.", "Reyes", "Arden LLC")[0] == (
        clf.predict("Reyes wired funds to Arden LLC.", "Reyes", "Arden LLC")[0]
    )
