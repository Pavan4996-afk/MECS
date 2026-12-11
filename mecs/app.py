from __future__ import annotations

import os
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox
from sqlalchemy.orm import Session

from mecs import samples
from mecs.application.audit import AuditLogger, NullAuditLogger
from mecs.application.ports import Embedder
from mecs.application.services import Services
from mecs.application.use_cases import (
    BuildReportData,
    BuildTimeline,
    ConcludeCase,
    CreateInvestigation,
    DeleteEvidence,
    DeleteInvestigation,
    DiscoverRelationships,
    ExportInvestigation,
    ExtractEntities,
    ImportEvidence,
    ImportInvestigationArchive,
    ListEntities,
    ListEvidence,
    ListInvestigations,
    ListRelationships,
    SearchEverything,
)
from mecs.config import Settings, load_settings
from mecs.infrastructure.audit_db import DbAuditLogger
from mecs.infrastructure.embeddings import SentenceTransformerEmbedder
from mecs.infrastructure.encrypted_db import EncryptedDatabase
from mecs.infrastructure.importers import build_default_registry
from mecs.infrastructure.migration import legacy_files, migrate_legacy
from mecs.infrastructure.nlp import SpacyEntityExtractor
from mecs.infrastructure.repositories import (
    SqlAlchemyAppMetaRepository,
    SqlAlchemyEntityRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyInvestigationRepository,
    SqlAlchemyRelationshipRepository,
)
from mecs.infrastructure.vault import Vault, WrongPassword
from mecs.logging_setup import configure_logging, get_logger
from mecs.ml.aggregator import Aggregator
from mecs.ml.algorithms import (
    ClassifierAlgorithm,
    CooccurrenceAlgorithm,
    EmbeddingAlgorithm,
    GraphInferenceAlgorithm,
    RuleAlgorithm,
)
from mecs.ml.conclusion import ConclusionEngine
from mecs.ml.engine import RelationshipEngine
from mecs.ml.registry import ModelRegistry, UntrustedModel
from mecs.ui.main_window import MainWindow
from mecs.ui.security_dialogs import CreatePasswordDialog, RecoveryKeyDialog, UnlockDialog
from mecs.ui.theme import load_stylesheet

__all__ = ["Services", "build_main_window", "main", "obtain_vault", "open_services"]


def _services_on_session(
    session: Session,
    embedder: Embedder | None = None,
    models_root: Path | None = None,
    audit: AuditLogger | None = None,
    model_key: bytes | None = None,
) -> Services:
    inv_repo = SqlAlchemyInvestigationRepository(session)
    ev_repo = SqlAlchemyEvidenceRepository(session)
    entity_repo = SqlAlchemyEntityRepository(session)
    relationship_repo = SqlAlchemyRelationshipRepository(session)
    registry = build_default_registry()
    extractor = SpacyEntityExtractor()
    embedder = embedder or SentenceTransformerEmbedder()
    audit = audit or NullAuditLogger()

    classifier = None
    if models_root is not None:
        try:
            loaded = ModelRegistry(models_root, trust_key=model_key).load_active(embedder)
        except UntrustedModel:
            # Never unpickle a file that does not match its signature: the
            # engine runs on its other four algorithms instead.
            get_logger("app").warning("relation model not loaded: failed integrity check")
            loaded = None
        if loaded is not None:
            classifier = loaded[0]

    engine = RelationshipEngine(
        text_algorithms=[
            RuleAlgorithm(),
            CooccurrenceAlgorithm(),
            EmbeddingAlgorithm(embedder),
            ClassifierAlgorithm(classifier),
        ],
        graph_algorithm=GraphInferenceAlgorithm(),
        aggregator=Aggregator(),
    )
    build_timeline = BuildTimeline(entity_repo, ev_repo)
    discover = DiscoverRelationships(
        ev_repo, entity_repo, relationship_repo, engine, audit
    )
    conclude_case = ConcludeCase(
        ev_repo, entity_repo, relationship_repo, build_timeline,
        ConclusionEngine(), audit=audit,
    )
    return Services(
        create_investigation=CreateInvestigation(inv_repo),
        list_investigations=ListInvestigations(inv_repo),
        delete_investigation=DeleteInvestigation(
            inv_repo, ev_repo, entity_repo, relationship_repo, audit
        ),
        import_evidence=ImportEvidence(ev_repo, registry, audit, inv_repo),
        list_evidence=ListEvidence(ev_repo),
        delete_evidence=DeleteEvidence(
            ev_repo, entity_repo, audit, relationship_repo, discover
        ),
        extract_entities=ExtractEntities(ev_repo, entity_repo, extractor, audit),
        list_entities=ListEntities(entity_repo),
        discover_relationships=discover,
        list_relationships=ListRelationships(relationship_repo),
        build_timeline=build_timeline,
        build_report_data=BuildReportData(
            inv_repo, ev_repo, entity_repo, relationship_repo, build_timeline,
            conclude_case,
        ),
        export_investigation=ExportInvestigation(
            inv_repo, ev_repo, entity_repo, relationship_repo, audit
        ),
        import_investigation_archive=ImportInvestigationArchive(
            inv_repo, ev_repo, entity_repo, relationship_repo, audit
        ),
        search=SearchEverything(ev_repo, entity_repo, relationship_repo),
        conclude_case=conclude_case,
        audit=audit,
    )


def open_services(settings: Settings, vault: Vault) -> tuple[Services, EncryptedDatabase]:
    """Services on the decrypted, in-memory database: the only way MECS opens
    case data (the GUI and scripts alike). Every commit is re-encrypted to disk."""
    db = EncryptedDatabase(vault)
    session = db.session_factory()()
    SqlAlchemyAppMetaRepository(session).set("last_started", datetime.now(UTC).isoformat())
    services = _services_on_session(
        session,
        models_root=settings.data_dir / "models",  # same engine as the GUI: all 5 algorithms
        audit=DbAuditLogger(session, vault.subkey("audit-chain")),
        model_key=vault.subkey("model-integrity"),
    )
    if vault.reset_with_recovery:
        services.audit.record("password_reset_with_recovery_key")
        vault.reset_with_recovery = False
    return services, db


def _try(open_vault: Callable[[], Vault], holder: dict[str, Vault]) -> bool:
    try:
        holder["vault"] = open_vault()
        return True
    except WrongPassword:
        return False


def obtain_vault(settings: Settings) -> Vault | None:
    """Unlock the existing vault, or create one (moving any old unencrypted data
    into it). Returns None if the user closes the dialog."""
    path = settings.vault_path
    if path.exists():
        holder: dict[str, Vault] = {}
        dialog = UnlockDialog(
            lambda secret: _try(lambda: Vault.unlock(path, secret), holder),
            lambda secret: _try(lambda: Vault.unlock_with_recovery(path, secret), holder),
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        vault = holder["vault"]
        if dialog.used_recovery:  # "Forgot password?": a new password is mandatory
            choose = CreatePasswordDialog(reset=True)
            if choose.exec() != QDialog.DialogCode.Accepted:
                return None
            vault.reset_password(choose.password())
            vault.reset_with_recovery = True
        return vault

    legacy = bool(legacy_files(settings.data_dir))
    create = CreatePasswordDialog(legacy=legacy)
    if create.exec() != QDialog.DialogCode.Accepted:
        return None
    vault, recovery = Vault.create(path, create.password())
    RecoveryKeyDialog(recovery).exec()
    # Always run: with old data it moves it in; on a fresh install it still adopts
    # the model files already in the models folder (e.g. copied from the zip),
    # which would otherwise be refused as unsigned.
    try:
        migrate_legacy(settings.data_dir, vault, delete_backups=create.delete_backups())
    except Exception as exc:  # keep the old files; start clean next launch
        path.unlink(missing_ok=True)
        get_logger("app").exception("setting up the encrypted store failed")
        QMessageBox.critical(
            None,
            "MECS",
            "Your existing cases could not be moved into the encrypted store, so "
            f"nothing was changed and your original files were kept.\n\n{exc}",
        )
        return None
    return vault


def build_main_window(
    app: QApplication, settings: Settings, vault: Vault, seed_samples: bool = False
) -> MainWindow:
    configure_logging(settings.log_level)
    log = get_logger("app")
    services, db = open_services(settings, vault)

    app.setStyleSheet(load_stylesheet())
    if seed_samples and samples.pending(settings.data_dir):
        notice = QLabel("Setting up the sample cases (only happens once)…")
        notice.setMargin(24)
        notice.show()
        app.processEvents()
        try:
            for inv in samples.seed_samples(services, settings.data_dir):
                log.info("loaded sample case %s", inv.name)
        except Exception:  # a broken sample must never stop the app opening
            log.exception("could not load the sample cases")
        finally:
            notice.close()
    log.info("MECS started; data dir at %s", settings.data_dir)
    return MainWindow(
        services,
        models_root=settings.data_dir / "models",
        settings=settings,
        vault=vault,
        database=db,
    )


def _report_unhandled(exc_type: type[BaseException], exc: BaseException, tb: object) -> None:
    """Last-resort handler: PyQt6 otherwise aborts the whole app on an error
    escaping a button handler. Every change is already encrypted to disk at
    the moment it is made, so the message can truthfully say nothing is lost."""
    get_logger("app").error("unhandled error", exc_info=(exc_type, exc, tb))  # type: ignore[arg-type]
    QMessageBox.critical(
        None,
        "MECS",
        f"Something went wrong: {exc}\n\nEverything saved before this is safe in "
        "your encrypted store.",
    )


def main() -> int:
    # The app never needs the network: its models are on disk. Refuse downloads
    # so nothing can leave the machine even if a library tries.
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    app = QApplication(sys.argv)
    sys.excepthook = _report_unhandled
    app.setStyleSheet(load_stylesheet())
    settings = load_settings()
    configure_logging(settings.log_level)
    vault = obtain_vault(settings)  # nothing is shown before this succeeds
    if vault is None:
        return 0
    window = build_main_window(app, settings, vault, seed_samples=True)
    window.show()
    return app.exec()
