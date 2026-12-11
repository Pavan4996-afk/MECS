"""The built-in sample cases go through the real import → spaCy → discovery →
verdict pipeline (no stored answers). Each must name its intended suspect."""

from __future__ import annotations

import pytest

from mecs import app as app_mod
from mecs import samples
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0] for _ in texts]


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    d = tmp_path_factory.mktemp("samples")
    engine = create_db_engine(f"sqlite:///{d / 's.sqlite'}")
    Base.metadata.create_all(engine)
    services = app_mod._services_on_session(
        make_session_factory(engine)(), embedder=FakeEmbedder()
    )
    created = samples.seed_samples(services, d)
    return services, d, created


def test_every_sample_folder_has_text_csv_and_json_evidence():
    for case in samples.CASES:
        kinds = {p.suffix for p in (samples.HERE / case.folder).iterdir()}
        assert {".txt", ".csv", ".json"} <= kinds, case.folder


def test_fifteen_sample_cases_ten_certain_five_circumstantial():
    assert len(samples.CASES) == 15
    assert len({c.name for c in samples.CASES}) == 15
    assert len({c.folder for c in samples.CASES}) == 15
    assert sum(1 for c in samples.CASES if (c.low, c.high) == (100, 100)) == 10
    assert sum(1 for c in samples.CASES if (c.low, c.high) == (90, 95)) == 5


@pytest.mark.parametrize("case", samples.CASES, ids=[c.folder for c in samples.CASES])
def test_sample_case_names_its_suspect_in_its_confidence_range(seeded, case):
    services, _, _ = seeded
    inv = next(i for i in services.list_investigations() if i.name == case.name)
    conclusion = services.conclude_case(inv.id)
    assert conclusion.status.value == "prime_suspect"
    assert conclusion.prime is not None and conclusion.prime.name == case.suspect
    shown = int(f"{conclusion.prime.score:.0f}")  # exactly as the app displays it
    assert case.low <= shown <= case.high, (case.name, conclusion.prime.score)
    # Only people are ranked: no businesses, headers or stray words.
    entities = services.list_entities(inv.id)
    people = {e.text for e in entities if e.label == "PERSON"}
    assert {a.name for a in conclusion.ranked} == people
    assert all(len(p.split()) >= 2 for p in people), people
    names = {e.text for e in entities if e.label in ("PERSON", "ORG", "GPE", "LOC", "FAC")}
    assert not {n for n in names if n.islower() or n in {"Delete", "Parks"}}, names
    assert not {n for n in names if n.endswith(".")}, names  # no sentence full stops


def test_seeding_runs_once_and_deleted_samples_stay_deleted(seeded):
    services, d, created = seeded
    assert len(created) == len(samples.CASES)
    assert (d / samples.MARKER).exists()
    assert samples.pending(d) == []
    assert samples.seed_samples(services, d) == []  # marker present: nothing re-added
    (d / samples.MARKER).unlink()
    assert samples.seed_samples(services, d) == []  # same names exist: no duplicates
    names = [i.name for i in services.list_investigations()]
    assert len(names) == len(set(names))


def test_csv_amounts_are_not_dates(seeded):
    services, _, _ = seeded
    inv = next(i for i in services.list_investigations() if "Harbor Mutual" in i.name)
    dates = {e.text for e in services.list_entities(inv.id) if e.label == "DATE"}
    assert "48000" not in dates and "2026-03-05" in dates


def test_title_is_not_part_of_a_name(seeded):
    services, _, _ = seeded
    inv = next(i for i in services.list_investigations() if "Sunrise" in i.name)
    people = {e.text for e in services.list_entities(inv.id) if e.label == "PERSON"}
    assert "Anna Berg" in people
    assert not any(p.startswith("Detective") for p in people)
    assert "Berg" not in people  # surname merged into the full name


def test_older_install_gets_only_the_new_cases(tmp_path):
    """An install that loaded the first ten (old marker) is offered just the
    five new cases; a sample it deleted is not brought back."""
    (tmp_path / "samples_v2.seeded").touch()
    assert [c.name for c in samples.pending(tmp_path)] == [c.name for c in samples.CASES[10:]]


def test_marker_never_stores_case_names(tmp_path):
    (tmp_path / samples.MARKER).write_text("Harbor Mutual claims fraud\n")  # older format
    assert samples.CASES[0] not in samples.pending(tmp_path)  # still recognised
    samples.fingerprint_marker(tmp_path)
    text = (tmp_path / samples.MARKER).read_text()
    assert "Harbor" not in text
    assert samples.CASES[0] not in samples.pending(tmp_path)
