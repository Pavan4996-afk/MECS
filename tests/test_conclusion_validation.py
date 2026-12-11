"""Ground-truth validation battery: synthetic cases with KNOWN correct verdicts.

The engine must get every scenario right or the gate fails — this is the
rule-system equivalent of the classifier's eval metrics. If a scenario fails,
fix the engine; NEVER adjust a scenario's ground truth to make it pass.
"""

from mecs.domain.entities import Entity, Relationship, RelationshipEvidence
from mecs.ml.conclusion import ConclusionEngine, ConclusionStatus


def _person(text: str) -> Entity:
    return Entity(None, 1, 1, text, "PERSON", 0, len(text))


def _org(text: str) -> Entity:
    return Entity(None, 1, 1, text, "ORG", 0, len(text))


def _rel(subject: str, relation: str, obj: str, confidence: float = 0.8) -> Relationship:
    return Relationship(
        None, 1, subject, relation, obj, confidence,
        [RelationshipEvidence("rule", confidence, "x")],
    )


def _run(docs, entities, relationships=()):
    entities_by_doc = [list(entities) for _ in docs]
    return ConclusionEngine().conclude(
        list(docs), entities_by_doc, list(relationships), [], ""
    )


def test_clear_culprit_is_convicted():
    docs = [
        ("wire-memo.txt",
         "Marcus Reyes wired cash to an offshore account. "
         "Reyes concealed the transfer from the board."),
        ("field-notes.txt",
         "Reyes deleted the transaction logs on Friday. "
         "Lena Voss reviewed the quarterly filings."),
        ("bank-records.txt",
         "A shell company controlled by Reyes diverted the funds."),
    ]
    entities = [_person("Marcus Reyes"), _person("Lena Voss")]
    rels = [
        _rel("Marcus Reyes", "transacted_with", "Arden LLC", 0.8),
        _rel("Marcus Reyes", "transacted_with", "Halcyon Trust", 0.8),
    ]
    result = _run(docs, entities, rels)
    assert result.status is ConclusionStatus.PRIME_SUSPECT
    assert result.prime is not None and result.prime.name == "Marcus Reyes"
    cited = " ".join(f.source for f in result.prime.findings)
    assert "wire-memo.txt" in cited and "field-notes.txt" in cited


def test_innocent_hub_is_not_convicted():
    """The investigator appears EVERYWHERE and is the most connected person,
    but only the real culprit is tied to incriminating sentences."""
    docs = [
        ("report-1.txt",
         "Inspector Cole interviewed the staff. "
         "Dana Frost wired funds to an unregistered account."),
        ("report-2.txt",
         "Inspector Cole reviewed the ledgers with the auditors. "
         "Frost concealed the withdrawals."),
        ("report-3.txt",
         "Inspector Cole filed the summary. Frost forged the signatures."),
        ("report-4.txt", "Inspector Cole closed the file for the quarter."),
    ]
    entities = [_person("Inspector Cole"), _person("Dana Frost")]
    rels = [
        _rel("Inspector Cole", "contacted", "Dana Frost", 0.7),
        _rel("Inspector Cole", "contacted", "Auditors", 0.7),
        _rel("Inspector Cole", "contacted", "Board", 0.7),
        _rel("Dana Frost", "transacted_with", "Shell Co", 0.8),
    ]
    result = _run(docs, entities, rels)
    assert result.status is ConclusionStatus.PRIME_SUSPECT
    assert result.prime is not None and result.prime.name == "Dana Frost"
    names = [a.name for a in result.ranked]
    assert "Inspector Cole" in names  # ranked, but not convicted


def test_lone_person_is_named():
    """Every case with a person gets a verdict, even without incriminating
    language."""
    docs = [
        ("a.txt", "Sam Hale met the vendors and approved the schedule."),
        ("b.txt", "Sam Hale chaired the meeting about deliveries."),
        ("c.txt", "Sam Hale signed the routine invoices."),
    ]
    entities = [_person("Sam Hale")]
    rels = [
        _rel("Sam Hale", "transacted_with", "Vendor A", 0.9),
        _rel("Sam Hale", "transacted_with", "Vendor B", 0.9),
        _rel("Vendor A", "transacted_with", "Vendor B", 0.5),
    ]
    result = _run(docs, entities, rels)
    assert result.status is ConclusionStatus.PRIME_SUSPECT
    assert result.prime is not None and result.prime.name == "Sam Hale"


def test_evenly_matched_suspects_still_name_one_deterministically():
    docs = [
        ("m1.txt", "Ann Cross wired the deposit. Ben Drake wired the balance."),
        ("m2.txt", "Ann Cross concealed a ledger. Ben Drake concealed a ledger."),
        ("m3.txt", "Ann Cross was seen leaving. Ben Drake was seen leaving."),
    ]
    entities = [_person("Ann Cross"), _person("Ben Drake")]
    result = _run(docs, entities)
    assert result.status is ConclusionStatus.PRIME_SUSPECT
    assert result.prime is not None and result.prime.name == "Ann Cross"  # tie → by name


def test_thin_case_still_names_the_person():
    docs = [("only.txt", "Pat Quinn transferred a file.")]
    entities = [_person("Pat Quinn")]
    result = _run(docs, entities)
    assert result.status is ConclusionStatus.PRIME_SUSPECT
    assert result.prime is not None and result.prime.name == "Pat Quinn"


def test_no_persons_case():
    docs = [("org.txt", "Vantage Holdings wired cash offshore.")]
    result = _run(docs, [_org("Vantage Holdings")])
    assert result.status is ConclusionStatus.NO_PERSONS


def test_subtle_culprit_beats_distractors():
    docs = [
        ("d1.txt",
         "Rita Marsh siphoned funds through a hidden account. "
         "Tom Wells transferred his shift."),
        ("d2.txt",
         "Marsh falsified the receipts. Marsh concealed the shortfall. "
         "Ada Kane deleted an old draft."),
    ]
    entities = [_person("Rita Marsh"), _person("Tom Wells"), _person("Ada Kane")]
    result = _run(docs, entities)
    assert result.status is ConclusionStatus.PRIME_SUSPECT
    assert result.prime is not None and result.prime.name == "Rita Marsh"
