"""Regression tests for every finding in AUDIT_REPORT.md.

Each test is named after its audit ID (C1, H3, M4, ...) so a finding can be
traced to the test that proves it stays fixed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import mecs.app as app_mod
from mecs.domain.entities import Entity
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.ml.conclusion import ConclusionEngine


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0] for _ in texts]


def _services(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 'a.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    return app_mod._services_on_session(session, embedder=FakeEmbedder()), session


def _write(tmp_path: Path, name: str, data: str | bytes) -> Path:
    path = tmp_path / name
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8")
    return path


# --- C2: duplicate evidence must not manufacture a verdict ------------------- #
def test_c2_duplicate_import_is_rejected(tmp_path: Path):
    services, _ = _services(tmp_path)
    inv = services.create_investigation("Case")
    memo = _write(tmp_path, "memo.txt", "Daniel Kessler wired cash offshore.")
    services.import_evidence(inv.id, memo)
    with pytest.raises(ValueError, match="already imported"):
        services.import_evidence(inv.id, memo)
    assert len(services.list_evidence(inv.id)) == 1


def test_c2_same_file_may_go_into_a_different_case(tmp_path: Path):
    services, _ = _services(tmp_path)
    memo = _write(tmp_path, "memo.txt", "Daniel Kessler wired cash offshore.")
    a = services.create_investigation("A")
    b = services.create_investigation("B")
    services.import_evidence(a.id, memo)
    services.import_evidence(b.id, memo)  # different case: allowed
    assert len(services.list_evidence(b.id)) == 1


def test_c2_engine_ignores_legacy_duplicate_documents():
    """Databases created before the import guard may already hold copies;
    the verdict must still count one document once."""
    text = (
        "Daniel Kessler wired cash offshore. Kessler concealed the transfer. "
        "Kessler deleted the logs."
    )
    person = [Entity(None, 1, 1, "Daniel Kessler", "PERSON", 0, 14)]
    once = ConclusionEngine().conclude([("m.txt", text)], [person], [], [], "")
    thrice = ConclusionEngine().conclude(
        [("m.txt", text)] * 3, [person] * 3, [], [], ""
    )
    assert thrice.ranked[0].score == once.ranked[0].score
    assert not any(f.signal == "corroboration" for f in thrice.ranked[0].findings)


# --- L1: no orphan evidence for a case that doesn't exist -------------------- #
def test_l1_import_into_missing_case_is_rejected(tmp_path: Path):
    services, _ = _services(tmp_path)
    memo = _write(tmp_path, "memo.txt", "Daniel Kessler wired cash offshore.")
    with pytest.raises(ValueError, match="case not found"):
        services.import_evidence(99999, memo)


def test_l1_foreign_keys_are_enforced(tmp_path: Path):
    from sqlalchemy import text

    _services_obj, session = _services(tmp_path)
    assert session.execute(text("PRAGMA foreign_keys")).scalar() == 1


# --- L2: empty files are not evidence ---------------------------------------- #
def test_l2_empty_file_is_rejected(tmp_path: Path):
    services, _ = _services(tmp_path)
    inv = services.create_investigation("Case")
    with pytest.raises(ValueError, match="no readable text"):
        services.import_evidence(inv.id, _write(tmp_path, "empty.txt", "   \n"))


# --- M4: non-UTF-8 text must not be corrupted -------------------------------- #
def test_m4_latin1_text_is_decoded_not_mangled(tmp_path: Path):
    services, _ = _services(tmp_path)
    inv = services.create_investigation("Case")
    path = _write(
        tmp_path, "latin1.txt",
        "Café owner José Martínez paid Kessler.".encode("latin-1"),
    )
    ev = services.import_evidence(inv.id, path)
    assert ev.content == "Café owner José Martínez paid Kessler."


def test_m4_csv_and_json_decode_the_same_way(tmp_path: Path):
    services, _ = _services(tmp_path)
    inv = services.create_investigation("Case")
    csv_path = _write(tmp_path, "l.csv", "name,city\nJosé,Zürich\n".encode("cp1252"))
    json_path = _write(tmp_path, "r.json", '{"name": "José"}'.encode("cp1252"))
    assert "José, Zürich" in services.import_evidence(inv.id, csv_path).content
    assert "José" in services.import_evidence(inv.id, json_path).content


def test_m4_utf8_bom_is_stripped(tmp_path: Path):
    services, _ = _services(tmp_path)
    inv = services.create_investigation("Case")
    path = _write(tmp_path, "bom.txt", "﻿Daniel Kessler".encode())
    assert services.import_evidence(inv.id, path).content == "Daniel Kessler"


# --- L7 / H5: extractor cleans spans and recognises people from context ------ #
def _extract(text: str) -> list[tuple[str, str]]:
    from mecs.infrastructure.nlp import SpacyEntityExtractor

    return [(t, label) for t, label, _s, _e in SpacyEntityExtractor().extract(text)]


def test_l7_trailing_lowercase_word_is_trimmed():
    ents = _extract(
        "Kessler bribed Grey to sign the falsified invoices. Grey works at Orion Holdings."
    )
    assert all(text != "Grey works" for text, _ in ents)
    assert any(text == "Grey" for text, _ in ents)


def test_l7_ocr_header_noise_is_trimmed():
    ents = _extract("INVOICE 4471 Orion Holdings paid Kessler")
    assert ("Orion Holdings", "ORG") in ents
    assert all("INVOICE" not in text for text, _ in ents)


def test_l7_spans_still_point_at_the_trimmed_text():
    from mecs.infrastructure.nlp import SpacyEntityExtractor

    text = "INVOICE 4471 Orion Holdings paid Kessler"
    for ent_text, _label, start, end in SpacyEntityExtractor().extract(text):
        assert text[start:end] == ent_text


def test_h5_role_apposition_marks_a_person():
    ents = _extract("Reyes, a director at Arden LLC, met with Lena Voss in Geneva.")
    assert ("Reyes", "PERSON") in ents
    assert ("Arden LLC", "ORG") in ents  # organisations are left alone


# --- C1 / H5: case-wide reconciliation --------------------------------------- #
def _e(text: str, label: str, evidence_id: int = 1) -> Entity:
    return Entity(None, 1, evidence_id, text, label, 0, len(text))


def _texts(entities: list[Entity]) -> list[tuple[str, str]]:
    return [(e.text, e.label) for e in entities]


def test_c1_surname_merges_into_the_full_name():
    from mecs.application.entity_resolution import reconcile

    out = reconcile([_e("Daniel Kessler", "PERSON"), _e("Kessler", "PERSON", 2)])
    assert _texts(out) == [("Daniel Kessler", "PERSON"), ("Daniel Kessler", "PERSON")]
    assert out[1].evidence_id == 2  # provenance preserved


def test_c1_shared_surname_is_left_ambiguous():
    from mecs.application.entity_resolution import reconcile

    out = reconcile(
        [_e("Daniel Kessler", "PERSON"), _e("Anna Kessler", "PERSON"), _e("Kessler", "PERSON")]
    )
    assert [e.text for e in out] == ["Daniel Kessler", "Anna Kessler", "Kessler"]


def test_h5_label_vote_and_full_name_relabel():
    from mecs.application.entity_resolution import reconcile

    out = reconcile(
        [_e("Marcus Reyes", "ORG"), _e("Reyes", "ORG"), _e("Reyes", "PERSON")]
    )
    assert _texts(out) == [("Marcus Reyes", "PERSON")] * 3


def test_h5_real_organisations_are_never_turned_into_people():
    from mecs.application.entity_resolution import reconcile

    out = reconcile(
        [_e("Kessler", "PERSON"), _e("Kessler Holdings", "ORG"), _e("Arden LLC", "ORG")]
    )
    assert _texts(out) == [
        ("Kessler", "PERSON"), ("Kessler Holdings", "ORG"), ("Arden LLC", "ORG")
    ]


def test_c1_verdict_names_the_suspect_not_inconclusive(tmp_path: Path):
    """The audit case: full name twice, surname afterwards. Before the fix the
    engine split him in two and returned INCONCLUSIVE."""
    services, _ = _services(tmp_path)
    inv = services.create_investigation("Case")
    for name, text in [
        ("memo.txt",
         "On 6 June 2026, Daniel Kessler wired $2,000,000 to Orion Holdings from "
         "Meridian Bank. Kessler concealed the transfer from the audit committee. "
         "Kessler deleted the transaction logs on 9 June 2026."),
        ("notes.txt",
         "Daniel Kessler met with Tomas Grey in Zurich on 12 June 2026. Kessler "
         "bribed Grey to sign the falsified invoices."),
    ]:
        ev = services.import_evidence(inv.id, _write(tmp_path, name, text))
        services.extract_entities(ev.id)
    services.discover_relationships(inv.id)
    result = services.conclude_case(inv.id)
    assert result.status.value == "prime_suspect"
    assert result.prime is not None and result.prime.name == "Daniel Kessler"
    assert "Kessler" not in [a.name for a in result.ranked]  # no split twin


# --- H3 / H4 / M1 / M6 / M7: relationship engine ----------------------------- #
_MEMO = (
    "On 6 June 2026, Daniel Kessler wired $2,000,000 to Orion Holdings from "
    "Meridian Bank. Kessler concealed the transfer from the audit committee. "
    "Priya Nair, a compliance officer at Meridian Bank, flagged the payment."
)
_NOTES = (
    "Daniel Kessler met with Tomas Grey in Zurich on 12 June 2026. Kessler bribed "
    "Grey to sign the falsified invoices. Grey works at Orion Holdings."
)


def _discover(tmp_path: Path, *texts: str):
    services, _ = _services(tmp_path)
    inv = services.create_investigation("Case")
    for i, text in enumerate(texts):
        ev = services.import_evidence(inv.id, _write(tmp_path, f"doc{i}.txt", text))
        services.extract_entities(ev.id)
    services.discover_relationships(inv.id)
    return services.list_relationships(inv.id)


def _triples(rels) -> set[tuple[str, str, str]]:
    return {(r.subject, r.relation, r.object) for r in rels}


def test_h3_amount_is_not_a_counterparty(tmp_path: Path):
    """spaCy misses 'Orion Holdings' in the memo but finds it in the notes;
    propagation recovers it, and the payment links to the company — never to
    the dollar amount sitting between them."""
    rels = _discover(tmp_path, _MEMO, _NOTES)
    assert ("Daniel Kessler", "transacted_with", "Orion Holdings") in _triples(rels)
    assert not [r for r in rels if "2,000,000" in (r.subject + r.object)]


def test_h3_job_facts_are_found(tmp_path: Path):
    triples = _triples(_discover(tmp_path, _MEMO, _NOTES))
    assert ("Priya Nair", "employed_by", "Meridian Bank") in triples
    assert ("Tomas Grey", "employed_by", "Orion Holdings") in triples


def test_h3_no_transaction_or_contact_with_a_place():
    from mecs.domain.entities import RelationshipCandidate
    from mecs.ml.aggregator import Aggregator
    from mecs.ml.algorithms import GraphInferenceAlgorithm
    from mecs.ml.engine import RelationshipEngine

    class Emits:
        def find(self, text, entities):
            return [
                RelationshipCandidate("Kessler", "transacted_with", "Geneva", 0.9, "x", "e"),
                RelationshipCandidate("Kessler", "contacted", "Lisbon", 0.9, "x", "e"),
                RelationshipCandidate("Orion", "employed_by", "Kessler", 0.9, "x", "e"),
                RelationshipCandidate("Kessler", "located_at", "Geneva", 0.9, "x", "e"),
            ]

    ents = [
        Entity(None, 1, 1, "Kessler", "PERSON", 0, 7),
        Entity(None, 1, 1, "Geneva", "GPE", 8, 14),
        Entity(None, 1, 1, "Lisbon", "GPE", 15, 21),
        Entity(None, 1, 1, "Orion", "ORG", 22, 27),
    ]
    rels = RelationshipEngine([Emits()], GraphInferenceAlgorithm(), Aggregator()).discover(
        [("x", ents)], 1
    )
    # only the one well-typed fact survives (an ORG can't be employed by a person)
    assert _triples(rels) == {("Kessler", "located_at", "Geneva")}


def test_h3_triggers_match_whole_words_only(tmp_path: Path):
    rels = _discover(tmp_path, "Daniel Kessler sold metal scrap to Orion Holdings.")
    assert not [r for r in rels if r.relation == "contacted"]  # "met" ⊄ "metal"


def test_h4_repeating_a_name_adds_no_evidence(tmp_path: Path):
    def conf(tmp: Path, text: str) -> float:
        rels = _discover(tmp, text)
        return next(
            r.confidence for r in rels
            if r.relation == "transacted_with" and "Stonegate" in r.object
        )

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    once = conf(tmp_path / "a", "Daniel Kessler transferred money to Stonegate Ltd.")
    twice = conf(
        tmp_path / "b",
        "Daniel Kessler (yes, Daniel Kessler) transferred money to Stonegate Ltd.",
    )
    assert once == twice


def test_m1_inference_only_links_people_and_organisations(tmp_path: Path):
    from mecs.application.entity_resolution import reconcile

    rels = _discover(tmp_path, _MEMO, _NOTES)
    services, _ = _services(tmp_path)
    inferred = [r for r in rels if r.relation == "associated_with"]
    places = {"Zurich", "Geneva", "Lisbon"}
    assert not [r for r in inferred if r.subject in places or r.object in places]
    assert reconcile  # imported for clarity of intent


def test_m6_m7_every_edge_cites_readable_evidence(tmp_path: Path):
    import re

    rels = _discover(tmp_path, _MEMO, _NOTES)
    for rel in rels:
        for ev in rel.evidence:
            assert not re.search(r"\b[a-z]+_[a-z_]+\b", ev.detail), ev.detail
            if ev.algorithm == "graph":
                assert ev.detail.startswith("Inferred"), ev.detail
            else:
                assert '"' in ev.detail, ev.detail  # quotes its source sentence


def test_m6_classifier_evidence_hides_model_internals():
    from mecs.ml.algorithms import ClassifierAlgorithm

    class Stub:
        def predict(self, text, s, o):
            return "located_at", 0.76

        def top_features(self, text, s, o):
            return ["words_between", "transferred", "subj_before_obj"]

    ents = [
        Entity(None, 1, 1, "Kessler", "PERSON", 0, 7),
        Entity(None, 1, 1, "Lisbon", "GPE", 35, 41),
    ]
    out = ClassifierAlgorithm(Stub()).find("Kessler transferred money to x in Lisbon.", ents)
    detail = out[0].evidence
    assert "located at" in detail and "76%" in detail and "transferred" in detail
    assert "words_between" not in detail and "subj_before_obj" not in detail


def test_propagation_reaches_documents_where_ner_found_nothing():
    from mecs.application.entity_resolution import propagate

    known = [Entity(None, 1, 1, "Orion Holdings", "ORG", 0, 14)]
    out = propagate(
        [(1, 1, "Orion Holdings"), (1, 2, "payment sent to Orion Holdings today")],
        [known, []],
    )
    assert [(e.text, e.evidence_id, e.start_char) for e in out[1]] == [
        ("Orion Holdings", 2, 16)
    ]


def test_same_name_different_punctuation_is_one_entity():
    from mecs.application.entity_resolution import reconcile

    out = reconcile([_e("Stonegate Ltd.", "ORG"), _e("Stonegate Ltd", "ORG")])
    # One spelling for both; the form without a sentence-ending stop wins.
    assert [e.text for e in out] == ["Stonegate Ltd", "Stonegate Ltd"]


# --- H1 / M8: search is scoped to the open case; wildcards are literal ------- #
def _two_cases(tmp_path: Path):
    services, session = _services(tmp_path)
    a = services.create_investigation("Case A")
    b = services.create_investigation("Case B")
    for inv, name, text in [
        (a, "a.txt", "Daniel Kessler paid ACC_1 account at Orion Holdings."),
        (b, "b.txt", "Daniel Kessler met ACCX1 holders in Geneva."),
    ]:
        ev = services.import_evidence(inv.id, _write(tmp_path, name, text))
        services.extract_entities(ev.id)
        services.discover_relationships(inv.id)
    return services, a, b


def test_h1_search_stays_inside_the_selected_case(tmp_path: Path):
    services, a, b = _two_cases(tmp_path)
    scoped = services.search("Kessler", a.id)
    assert {e.investigation_id for e in scoped.evidence} == {a.id}
    assert {e.investigation_id for e in scoped.entities} == {a.id}
    assert {r.investigation_id for r in scoped.relationships} <= {a.id}
    everywhere = services.search("Kessler")  # no case selected: all cases
    assert {e.investigation_id for e in everywhere.evidence} == {a.id, b.id}


def test_h1_topbar_search_uses_the_open_case(tmp_path: Path, qtbot):
    from mecs.ui.main_window import MainWindow

    services, a, _b = _two_cases(tmp_path)
    window = MainWindow(services)
    qtbot.addWidget(window)
    window.case_combo.setCurrentIndex(
        next(i for i in range(window.case_combo.count()) if window.case_combo.itemData(i) == a.id)
    )
    window.search_box.setText("Kessler")
    window._on_search()
    items = [window.search_view.results_list.item(i).text()
             for i in range(window.search_view.results_list.count())]
    assert any("a.txt" in t for t in items) and not any("b.txt" in t for t in items)
    assert "Case A" in window.search_view.summary.text()


def test_m8_like_wildcards_are_literal(tmp_path: Path):
    services, a, _b = _two_cases(tmp_path)
    assert not services.search("%").evidence
    hits = services.search("ACC_1").evidence
    assert [e.filename for e in hits] == ["a.txt"]  # not ACCX1


# --- H2: deleting evidence must not leave ghost relationships ----------------- #
def test_h2_relationships_from_deleted_evidence_disappear(tmp_path: Path):
    services, _ = _services(tmp_path)
    inv = services.create_investigation("Case")
    ids = {}
    for name, text in [("memo.txt", _MEMO), ("notes.txt", _NOTES)]:
        ev = services.import_evidence(inv.id, _write(tmp_path, name, text))
        services.extract_entities(ev.id)
        ids[name] = ev.id
    services.discover_relationships(inv.id)
    services.delete_evidence(ids["memo.txt"])
    rels = services.list_relationships(inv.id)
    memo_only = {"Meridian Bank", "Priya Nair"}
    assert not [r for r in rels if {r.subject, r.object} & memo_only]
    assert ("Daniel Kessler", "contacted", "Tomas Grey") in _triples(rels)  # notes kept


def test_h2_delete_does_not_discover_when_never_run(tmp_path: Path):
    services, _ = _services(tmp_path)
    inv = services.create_investigation("Case")
    a = services.import_evidence(inv.id, _write(tmp_path, "a.txt", _MEMO))
    services.import_evidence(inv.id, _write(tmp_path, "b.txt", _NOTES))
    services.delete_evidence(a.id)
    assert services.list_relationships(inv.id) == []


# --- M9: the scripting entry point runs the same engine as the GUI ------------ #
def test_m9_open_services_loads_the_trained_model(tmp_path: Path, monkeypatch):
    from mecs.app import open_services
    from mecs.config import load_settings
    from mecs.infrastructure.vault import Vault

    seen: list[tuple[Path | None, bool]] = []

    def spy(session, embedder=None, models_root=None, audit=None, model_key=None):
        seen.append((models_root, model_key is not None))
        return None

    monkeypatch.setattr(app_mod, "_services_on_session", spy)
    settings = load_settings(tmp_path)
    vault, _ = Vault.create(settings.vault_path, "correct horse battery", n=2**14)
    open_services(settings, vault)
    assert seen == [(tmp_path / "models", True)]  # models are integrity-checked


# --- M2 / M3 / M6: the Models panel tells the truth, in plain words ---------- #
def _fake_models(root: Path) -> None:
    import json

    for version, f1 in [("20260629T130920830789", 0.8078), ("20260710T153911567214", 0.8626)]:
        d = root / version
        d.mkdir(parents=True)
        (d / "model.joblib").write_bytes(b"stub")
        (d / "metrics.json").write_text(json.dumps({
            "macro_f1": f1, "micro_f1": f1,
            "per_relation": {"transacted_with": {"precision": 1, "recall": 1, "f1": 1}},
        }))
        (d / "manifest.json").write_text(json.dumps({"n_train": 55100}))


def test_m3_models_panel_shows_the_active_model_not_the_latest(tmp_path: Path, qtbot):
    from mecs.ml.registry import ModelRegistry
    from mecs.ui.ml_workspace_view import MLWorkspaceView

    _fake_models(tmp_path)
    ModelRegistry(tmp_path).set_active("20260629T130920830789")
    view = MLWorkspaceView(tmp_path)
    qtbot.addWidget(view)
    assert "0.808" in view.heading.text() and "0.863" not in view.heading.text()


def test_m6_models_panel_uses_plain_words(tmp_path: Path, qtbot):
    from mecs.ui.ml_workspace_view import MLWorkspaceView

    _fake_models(tmp_path)
    view = MLWorkspaceView(tmp_path)
    qtbot.addWidget(view)
    assert view.metrics_table.item(0, 0).text() == "Transacted with"
    assert "20260710T" not in view.heading.text()
    assert "10 Jul 2026" in view.heading.text()


def test_m2_training_refuses_without_real_data(tmp_path: Path):
    from mecs.ui.ml_workspace_view import find_real_training_data

    assert find_real_training_data([tmp_path / "missing.jsonl"]) is None
    real = tmp_path / "training_data" / "real.jsonl"
    real.parent.mkdir()
    real.write_text("{}\n")
    assert find_real_training_data([tmp_path / "missing.jsonl", real]) == real


def test_m2_default_search_covers_repo_and_bundle_layouts():
    from mecs.ui.ml_workspace_view import REAL_DATA_CANDIDATES

    names = {p.relative_to(p.parents[1]).as_posix() for p in REAL_DATA_CANDIDATES}
    assert {"external/real.jsonl", "training_data/real.jsonl"} <= names
    assert all(p.is_absolute() for p in REAL_DATA_CANDIDATES)  # no cwd dependence


# --- L3 / L4 / L5: counts, types and dates read correctly -------------------- #
def test_l3_summary_counts_match_the_table():
    import dataclasses

    from mecs.infrastructure.reports import render_markdown
    from tests.test_reports import sample_report_data

    data = dataclasses.replace(
        sample_report_data(),
        entities=[_e("Reyes", "PERSON"), _e("Reyes", "PERSON"), _e("Arden LLC", "ORG")],
    )
    md = render_markdown(data)
    assert "People, places & organizations: **2** (3 mentions)" in md


def test_l4_amounts_are_money_not_accounts():
    from mecs.ui.entity_types import type_for

    assert type_for("MONEY") == "money"
    assert type_for("CARDINAL") == "number"


def test_l5_dates_parse_and_display_honestly():
    from datetime import date

    from mecs.application.dates import display_date, parse_date

    assert parse_date("06/14/2026") == date(2026, 6, 14)  # month/day
    assert parse_date("14/06/2026") == date(2026, 6, 14)  # day/month
    assert parse_date("05/06/2026") is None  # ambiguous: never guessed
    assert parse_date("the 5th of May 2026") == date(2026, 5, 5)
    assert parse_date("May 5th, 2026") == date(2026, 5, 5)
    assert display_date("6 June 2026", date(2026, 6, 6)) == "2026-06-06"
    assert display_date("June 2026", parse_date("June 2026")) == "June 2026"  # no fake day
    assert display_date("2026", parse_date("2026")) == "2026"
    assert display_date("Q3 2026", None) == "Q3 2026 (date unclear)"


# --- L8: extraction and report exports are on the audit trail ---------------- #
def test_l8_extraction_and_report_export_are_audited(tmp_path: Path, qtbot):
    import json

    from mecs.application.audit import FileAuditLogger
    from mecs.infrastructure.reports import ReportFormat
    from mecs.ui.reports_view import ReportsView

    engine = create_db_engine(f"sqlite:///{tmp_path / 'a.sqlite'}")
    Base.metadata.create_all(engine)
    log = tmp_path / "audit.log"
    services = app_mod._services_on_session(
        make_session_factory(engine)(), embedder=FakeEmbedder(), audit=FileAuditLogger(log)
    )
    inv = services.create_investigation("Case")
    ev = services.import_evidence(inv.id, _write(tmp_path, "m.txt", _MEMO))
    services.extract_entities(ev.id)
    view = ReportsView(services)
    qtbot.addWidget(view)
    out = view.generate(inv.id, ReportFormat.MARKDOWN, tmp_path / "r.md")
    actions = [json.loads(line)["action"] for line in log.read_text().splitlines()]
    assert "extract_entities" in actions and "export_report" in actions
    export = [json.loads(x) for x in log.read_text().splitlines()][-1]
    import hashlib
    assert export["details"]["sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
