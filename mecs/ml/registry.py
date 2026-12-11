from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mecs.application.ports import Embedder
from mecs.ml.classifier import RelationClassifier

TRUST_FILE = "TRUSTED.json"


class UntrustedModel(Exception):
    """The model file is unsigned, or changed after it was signed. It is NOT
    loaded: model files are pickles, and unpickling a swapped file would run
    whatever code it contains."""


def _fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def friendly_version(version: str) -> str:
    """'20260710T153911567214' → 'Trained 10 Jul 2026, 15:39' (falls back to
    the raw id for versions not named by timestamp)."""
    try:
        when = datetime.strptime(version, "%Y%m%dT%H%M%S%f")
    except ValueError:
        return version
    return f"Trained {when.day} {when:%b %Y, %H:%M}"


class ModelRegistry:
    def __init__(self, root: Path, trust_key: bytes | None = None) -> None:
        self._root = Path(root)
        # With a key (the app, after unlock) only signed model files load.
        # Without one (command-line training, tests) behaviour is unchanged.
        self._key = trust_key

    # ---- integrity ---------------------------------------------------------- #
    def _signature(self, version: str) -> str:
        assert self._key is not None
        fingerprint = _fingerprint(self._root / version / "model.joblib")
        message = f"{version}:{fingerprint}".encode()
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()

    def _trusted(self) -> dict[str, str]:
        path = self._root / TRUST_FILE
        if not path.exists():
            return {}
        try:
            table = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            return {}
        return table if isinstance(table, dict) else {}

    def trust(self, version: str) -> None:
        """Sign a model file as it is now (done when the app saves or adopts it)."""
        if self._key is None:
            return
        table = self._trusted()
        table[version] = self._signature(version)
        self._root.mkdir(parents=True, exist_ok=True)
        (self._root / TRUST_FILE).write_text(json.dumps(table, indent=2), encoding="utf-8")

    def is_trusted(self, version: str) -> bool:
        if self._key is None:
            return True
        expected = self._trusted().get(version)
        if expected is None or not (self._root / version / "model.joblib").exists():
            return False
        return hmac.compare_digest(expected, self._signature(version))

    def _require_trusted(self, version_dir: Path) -> None:
        if not self.is_trusted(version_dir.name):
            raise UntrustedModel(f"model {version_dir.name} failed its integrity check")

    def save(
        self,
        classifier: RelationClassifier,
        metrics: dict[str, Any],
        manifest: dict[str, Any],
    ) -> str:
        version = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        version_dir = self._root / version
        version_dir.mkdir(parents=True, exist_ok=True)
        classifier.save(version_dir / "model.joblib")
        (version_dir / "metrics.json").write_text(
            json.dumps(metrics, indent=2), encoding="utf-8"
        )
        (version_dir / "manifest.json").write_text(
            json.dumps({**manifest, "version": version}, indent=2), encoding="utf-8"
        )
        self.trust(version)
        return version

    def versions(self) -> list[str]:
        if not self._root.exists():
            return []
        return sorted(p.name for p in self._root.iterdir() if (p / "model.joblib").exists())

    def latest_dir(self) -> Path | None:
        versions = self.versions()
        return self._root / versions[-1] if versions else None

    # ---- active-version selection ----------------------------------------- #
    @property
    def _pointer(self) -> Path:
        return self._root / "ACTIVE"

    def active_version(self) -> str | None:
        """The selected version, or the latest if none/stale is selected."""
        versions = self.versions()
        if not versions:
            return None
        if self._pointer.exists():
            selected = self._pointer.read_text(encoding="utf-8").strip()
            if selected in versions:
                return selected
        return versions[-1]

    def set_active(self, version: str) -> None:
        if version not in self.versions():
            raise ValueError(f"unknown model version: {version}")
        self._root.mkdir(parents=True, exist_ok=True)
        self._pointer.write_text(version, encoding="utf-8")

    def active_dir(self) -> Path | None:
        version = self.active_version()
        return self._root / version if version is not None else None

    def latest_report(self) -> dict[str, Any] | None:
        """Read the latest version's metrics + manifest without loading the model."""
        latest = self.latest_dir()
        if latest is None:
            return None
        return {
            "version": latest.name,
            "metrics": json.loads((latest / "metrics.json").read_text(encoding="utf-8")),
            "manifest": json.loads((latest / "manifest.json").read_text(encoding="utf-8")),
        }

    def load_latest(
        self, embedder: Embedder
    ) -> tuple[RelationClassifier, dict[str, Any]] | None:
        latest = self.latest_dir()
        if latest is None:
            return None
        self._require_trusted(latest)
        classifier = RelationClassifier.load(latest / "model.joblib", embedder)
        metrics = json.loads((latest / "metrics.json").read_text(encoding="utf-8"))
        return classifier, metrics

    def active_report(self) -> dict[str, Any] | None:
        """The selected (active) version's metrics + manifest, without loading it."""
        active = self.active_dir()
        if active is None:
            return None
        return {
            "version": active.name,
            "metrics": json.loads((active / "metrics.json").read_text(encoding="utf-8")),
            "manifest": json.loads((active / "manifest.json").read_text(encoding="utf-8")),
        }

    def load_active(
        self, embedder: Embedder
    ) -> tuple[RelationClassifier, dict[str, Any]] | None:
        active = self.active_dir()
        if active is None:
            return None
        self._require_trusted(active)
        classifier = RelationClassifier.load(active / "model.joblib", embedder)
        metrics = json.loads((active / "metrics.json").read_text(encoding="utf-8"))
        return classifier, metrics
