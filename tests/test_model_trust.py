import pytest

from mecs.ml.registry import ModelRegistry, UntrustedModel

KEY = b"k" * 32


def _fake_version(root, name="20260101T000000000000", payload=b"model-bytes"):
    d = root / name
    d.mkdir(parents=True)
    (d / "model.joblib").write_bytes(payload)
    (d / "metrics.json").write_text("{}")
    (d / "manifest.json").write_text("{}")
    return name


def test_signed_model_is_trusted(tmp_path):
    reg = ModelRegistry(tmp_path, trust_key=KEY)
    v = _fake_version(tmp_path)
    reg.trust(v)
    assert reg.is_trusted(v)


def test_swapped_model_file_is_refused_before_unpickling(tmp_path, monkeypatch):
    reg = ModelRegistry(tmp_path, trust_key=KEY)
    v = _fake_version(tmp_path)
    reg.trust(v)
    (tmp_path / v / "model.joblib").write_bytes(b"malicious pickle")
    loaded = []
    monkeypatch.setattr(
        "mecs.ml.registry.RelationClassifier.load", lambda *a, **k: loaded.append(1)
    )
    with pytest.raises(UntrustedModel):
        reg.load_active(embedder=None)
    with pytest.raises(UntrustedModel):
        reg.load_latest(embedder=None)
    assert loaded == []  # joblib/pickle never ran


def test_unsigned_model_is_refused(tmp_path):
    reg = ModelRegistry(tmp_path, trust_key=KEY)
    _fake_version(tmp_path)
    with pytest.raises(UntrustedModel):
        reg.load_active(embedder=None)


def test_signature_made_with_another_key_is_refused(tmp_path):
    v = _fake_version(tmp_path)
    ModelRegistry(tmp_path, trust_key=b"x" * 32).trust(v)
    assert not ModelRegistry(tmp_path, trust_key=KEY).is_trusted(v)


def test_without_a_key_behaviour_is_unchanged(tmp_path, monkeypatch):
    v = _fake_version(tmp_path)
    reg = ModelRegistry(tmp_path)
    assert reg.is_trusted(v)
    monkeypatch.setattr("mecs.ml.registry.RelationClassifier.load", lambda *a, **k: "clf")
    assert reg.load_active(embedder=None) == ("clf", {})


def test_saved_models_are_signed_automatically(tmp_path):
    class FakeClassifier:
        def save(self, path):
            path.write_bytes(b"trained")

    reg = ModelRegistry(tmp_path, trust_key=KEY)
    version = reg.save(FakeClassifier(), {"macro_f1": 0.9}, {"n": 1})
    assert reg.is_trusted(version)
