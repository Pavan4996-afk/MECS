from mecs.domain.entities import Entity, Relationship, RelationshipEvidence
from mecs.ml.conclusion import (
    INCRIMINATING_TERMS,
    ConclusionEngine,
    ConclusionStatus,
    _name_pattern,
    _terms_in,
)


def test_name_pattern_uses_word_boundaries():
    pattern = _name_pattern("Marcus Reyes")
    assert pattern.search("Marcus Reyes wired the funds")
    assert pattern.search("the memo names REYES twice")      # surname, any case
    assert not pattern.search("Reyeson Corp filed papers")   # no substring hits
    assert not pattern.search("dreyes@example.com")          # boundary holds


def test_name_pattern_short_surname_not_matched_alone():
    # Final token under 4 chars is too ambiguous to match alone.
    pattern = _name_pattern("Li Wu")
    assert pattern.search("Li Wu signed")
    assert not pattern.search("the wu-tang files")


def test_terms_in_finds_incriminating_words_on_boundaries():
    text = "he wired cash to an offshore shell account."
    found = _terms_in(text, INCRIMINATING_TERMS)
    assert "wired" in found and "offshore" in found and "shell" in found
    assert "cash" in found
    assert _terms_in("the cashier transferred departments", INCRIMINATING_TERMS) == [
        "transferred"
    ]  # 'cashier' must NOT match 'cash'


def _person(text: str, evidence_id: int = 1) -> Entity:
    return Entity(None, 1, evidence_id, text, "PERSON", 0, len(text))


def _rel(subject: str, relation: str, obj: str, confidence: float = 0.8) -> Relationship:
    return Relationship(
        None, 1, subject, relation, obj, confidence,
        [RelationshipEvidence("rule", confidence, "x")],
    )


def _conclude(docs, persons, relationships=(), timeline=(), focus=""):
    entities_by_doc = [[_person(p) for p in persons] for _ in docs]
    return ConclusionEngine().conclude(
        list(docs), entities_by_doc, list(relationships), list(timeline), focus
    )


def test_no_persons_verdict():
    result = _conclude([("a.txt", "Vantage wired cash offshore.")], persons=[])
    assert result.status is ConclusionStatus.NO_PERSONS
    assert result.prime is None


def test_findings_cite_filename_and_sentence():
    docs = [("wire-memo.txt", "Marcus Reyes wired cash to an offshore account.")]
    result = _conclude(docs, persons=["Marcus Reyes"])
    s1 = [f for f in result.ranked[0].findings if f.signal == "incriminating_language"]
    assert len(s1) == 1
    assert "wire-memo.txt" in s1[0].source
    assert "offshore" in s1[0].detail  # detail names the matched terms


def test_corroboration_counts_distinct_files_only():
    one = _conclude([("a.txt", "Reyes attended.")], persons=["Reyes"])
    assert not any(f.signal == "corroboration" for f in one.ranked[0].findings)
    three = _conclude(
        [("a.txt", "Reyes was there."), ("b.txt", "Reyes again."), ("c.txt", "Reyes.")],
        persons=["Reyes"],
    )
    s4 = [f for f in three.ranked[0].findings if f.signal == "corroboration"]
    assert len(s4) == 1 and abs(s4[0].points - 3.0) < 1e-9  # 1.5 × (3−1)


def test_focus_terms_double_matching_findings_only():
    docs = [
        ("m.txt", "Reyes wired the escrow funds. Voss deleted the backup logs."),
    ]
    plain = _conclude(docs, persons=["Reyes", "Voss"])
    focused = _conclude(docs, persons=["Reyes", "Voss"], focus="escrow")
    def s1_points(result, name):
        person = next(a for a in result.ranked if a.name == name)
        return sum(f.points for f in person.findings if f.signal == "incriminating_language")
    assert s1_points(focused, "Reyes") == 2 * s1_points(plain, "Reyes")
    assert s1_points(focused, "Voss") == s1_points(plain, "Voss")  # no focus match
    reyes = next(a for a in focused.ranked if a.name == "Reyes")
    assert any("[FOCUS]" in f.detail for f in reyes.findings)


def test_deterministic_and_alphabetical_tiebreak():
    docs = [("a.txt", "Alice wired cash. Bob wired cash.")]
    first = _conclude(docs, persons=["Bob", "Alice"])
    second = _conclude(docs, persons=["Bob", "Alice"])
    assert first == second
    assert [a.name for a in first.ranked] == ["Alice", "Bob"]  # tie → alphabetical


def test_conclude_case_use_case_end_to_end(tmp_path):
    from pathlib import Path

    import mecs.app as app_mod
    from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
    from mecs.infrastructure.repositories import SqlAlchemyEntityRepository

    engine = create_db_engine(f"sqlite:///{tmp_path / 'c.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()

    class FakeEmbedder:
        def encode(self, texts):
            return [[0.0, 0.0, 0.0] for _ in texts]

    services = app_mod._services_on_session(session, embedder=FakeEmbedder())
    inv = services.create_investigation("Conclusion case")
    entity_repo = SqlAlchemyEntityRepository(session)

    text = (
        "Marcus Reyes wired cash to an offshore account. "
        "Reyes concealed the transfer. Reyes deleted the logs."
    )
    f: Path = tmp_path / "memo.txt"
    f.write_text(text)
    evidence = services.import_evidence(inv.id, f)
    # Plant the PERSON entity directly (spaCy-free test).
    from mecs.domain.entities import Entity as DomainEntity

    entity_repo.add_many(
        [DomainEntity(None, inv.id, evidence.id, "Marcus Reyes", "PERSON", 0, 12)]
    )
    session.commit()

    result = services.conclude_case(inv.id)
    assert result.ranked and result.ranked[0].name == "Marcus Reyes"
    assert any(
        f2.signal == "incriminating_language" for f2 in result.ranked[0].findings
    )
