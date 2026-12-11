from pathlib import Path

from mecs.ml.classifier import RelationClassifier
from mecs.ml.dataset import generate_synthetic, split_dataset


class FakeEmbedder:
    def encode(self, texts):
        return [[float(len(t) % 7) / 7.0, 0.2, 0.3] for t in texts]


def test_train_without_val_uses_default_and_predicts():
    examples = generate_synthetic(300, seed=1)
    clf = RelationClassifier.train(examples, FakeEmbedder(), seed=1)
    relation, confidence = clf.predict(
        examples[0].text, examples[0].subject, examples[0].object
    )
    assert relation in clf.relations
    assert 0.0 <= confidence <= 1.0
    assert clf.chosen["model"] == "logreg" and clf.chosen["val_macro_f1"] is None


def test_train_with_val_selects_on_validation():
    examples = generate_synthetic(600, seed=2)
    train, val, _test = split_dataset(examples, seed=2)
    clf = RelationClassifier.train(train, FakeEmbedder(), seed=2, val=val)
    assert clf.chosen["model"] in ("logreg", "linear_svc")
    assert clf.chosen["val_macro_f1"] is not None
    assert 0.0 <= clf.chosen["val_macro_f1"] <= 1.0


def test_save_load_round_trip_preserves_predictions(tmp_path: Path):
    examples = generate_synthetic(300, seed=3)
    clf = RelationClassifier.train(examples, FakeEmbedder(), seed=3)
    path = tmp_path / "model" / "clf.joblib"
    clf.save(path)
    loaded = RelationClassifier.load(path, FakeEmbedder())
    sample = examples[5]
    assert loaded.predict(sample.text, sample.subject, sample.object) == clf.predict(
        sample.text, sample.subject, sample.object
    )
    assert loaded.chosen == clf.chosen


def test_top_features_still_names_surface_signals():
    examples = generate_synthetic(300, seed=4)
    clf = RelationClassifier.train(examples, FakeEmbedder(), seed=4)
    sample = next(ex for ex in examples if ex.relation == "employed_by")
    names = clf.top_features(sample.text, sample.subject, sample.object)
    assert isinstance(names, list)
    assert all(isinstance(n, str) for n in names)
