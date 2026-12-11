from pathlib import Path

from mecs.ml.classifier import RelationClassifier
from mecs.ml.dataset import generate_synthetic, split_dataset
from mecs.ml.evaluation import evaluate
from mecs.ml.registry import ModelRegistry
from mecs.ml.train import run_training


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def test_registry_save_and_load_latest(tmp_path: Path):
    examples = generate_synthetic(120, seed=5)
    train, _v, test = split_dataset(examples, seed=5)
    clf = RelationClassifier.train(train, FakeEmbedder(), seed=5)
    metrics = evaluate(clf, test)
    registry = ModelRegistry(tmp_path / "models")
    version = registry.save(clf, metrics, {"seed": 5})
    assert version in registry.versions()

    loaded = registry.load_latest(FakeEmbedder())
    assert loaded is not None
    loaded_clf, loaded_metrics = loaded
    assert loaded_metrics["macro_f1"] == metrics["macro_f1"]
    assert loaded_clf.predict("Reyes is a director at Vantage.", "Reyes", "Vantage")[0]


def test_load_latest_none_when_empty(tmp_path: Path):
    assert ModelRegistry(tmp_path / "empty").load_latest(FakeEmbedder()) is None


def _save_dummy(registry: ModelRegistry, seed: int) -> str:
    train, _v, test = split_dataset(generate_synthetic(120, seed=seed), seed=seed)
    clf = RelationClassifier.train(train, FakeEmbedder(), seed=seed)
    metrics = evaluate(clf, test)
    return registry.save(clf, metrics, {"seed": seed})


def test_active_version_defaults_to_latest(tmp_path: Path):
    registry = ModelRegistry(tmp_path / "models")
    v1 = _save_dummy(registry, 1)
    v2 = _save_dummy(registry, 2)
    assert sorted([v1, v2]) == registry.versions()
    # with no explicit selection, the active version is the latest
    assert registry.active_version() == registry.versions()[-1]


def test_set_active_persists_and_loads_selected(tmp_path: Path):
    registry = ModelRegistry(tmp_path / "models")
    v1 = _save_dummy(registry, 1)
    _v2 = _save_dummy(registry, 2)
    registry.set_active(v1)
    assert registry.active_version() == v1
    # a fresh registry instance reads the persisted pointer
    assert ModelRegistry(tmp_path / "models").active_version() == v1
    loaded = registry.load_active(FakeEmbedder())
    assert loaded is not None
    assert registry.active_report()["version"] == v1


def test_set_active_rejects_unknown_version(tmp_path: Path):
    registry = ModelRegistry(tmp_path / "models")
    _save_dummy(registry, 1)
    try:
        registry.set_active("does-not-exist")
        raised = False
    except ValueError:
        raised = True
    assert raised


def test_active_version_falls_back_when_pointer_stale(tmp_path: Path):
    registry = ModelRegistry(tmp_path / "models")
    _save_dummy(registry, 1)
    (tmp_path / "models" / "ACTIVE").write_text("ghost-version", encoding="utf-8")
    assert registry.active_version() == registry.versions()[-1]


def test_run_training_end_to_end(tmp_path: Path):
    registry = ModelRegistry(tmp_path / "models")
    version, metrics = run_training(300, seed=9, embedder=FakeEmbedder(), registry=registry)
    assert version in registry.versions()
    assert "macro_f1" in metrics
    assert metrics["n_test"] > 0
