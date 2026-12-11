from pathlib import Path

from mecs.ml.classifier import RelationClassifier
from mecs.ml.dataset import generate_synthetic, split_dataset
from mecs.ml.evaluation import evaluate
from mecs.ml.registry import ModelRegistry
from mecs.ui.ml_workspace_view import MLWorkspaceView


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def test_empty_state_when_no_model(tmp_path: Path, qtbot):
    view = MLWorkspaceView(tmp_path / "models")
    qtbot.addWidget(view)
    assert not view.empty_label.isHidden()
    assert view.metrics_table.rowCount() == 0


def test_shows_metrics_when_model_present(tmp_path: Path, qtbot):
    train, _v, test = split_dataset(generate_synthetic(180, seed=4), seed=4)
    clf = RelationClassifier.train(train, FakeEmbedder(), seed=4)
    metrics = evaluate(clf, test)
    registry = ModelRegistry(tmp_path / "models")
    registry.save(clf, metrics, {"seed": 4, "n_train": len(train)})

    view = MLWorkspaceView(tmp_path / "models")
    qtbot.addWidget(view)
    assert view.empty_label.isHidden()
    assert view.metrics_table.rowCount() == len(metrics["per_relation"])


def test_train_button_runs_threaded_training_and_refreshes(tmp_path: Path, qtbot):
    models_root = tmp_path / "models"
    calls: list[str] = []

    def fake_train() -> str:
        # simulate a finished training run by writing a model into the registry
        train, _v, test = split_dataset(generate_synthetic(180, seed=2), seed=2)
        clf = RelationClassifier.train(train, FakeEmbedder(), seed=2)
        metrics = evaluate(clf, test)
        version = ModelRegistry(models_root).save(clf, metrics, {"seed": 2})
        calls.append(version)
        return version

    view = MLWorkspaceView(models_root, train_fn=fake_train)
    qtbot.addWidget(view)

    view.start_training()
    assert not view.train_button.isEnabled()  # disabled while running
    qtbot.waitUntil(lambda: view.train_button.isEnabled(), timeout=5000)

    assert len(calls) == 1
    assert view.empty_label.isHidden()  # metrics now shown
    assert view.metrics_table.rowCount() > 0


def test_train_failure_re_enables_button(tmp_path: Path, qtbot):
    def boom() -> str:
        raise RuntimeError("nope")

    view = MLWorkspaceView(tmp_path / "models", train_fn=boom)
    qtbot.addWidget(view)
    view.start_training()
    qtbot.waitUntil(lambda: view.train_button.isEnabled(), timeout=5000)
    assert "failed" in view.status.text().lower()
