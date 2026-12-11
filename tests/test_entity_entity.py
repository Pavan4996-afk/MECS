from mecs.domain.entities import Entity


def test_entity_construct():
    e = Entity(
        id=None,
        investigation_id=1,
        evidence_id=2,
        text="Vantage Holdings",
        label="ORG",
        start_char=10,
        end_char=26,
    )
    assert e.text == "Vantage Holdings"
    assert e.label == "ORG"
    assert e.evidence_id == 2
