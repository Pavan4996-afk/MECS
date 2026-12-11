"""Gate-safe tests for the external-dataset converters.

These exercise the *pure* parsing/mapping logic only — never the network. The
actual download functions in ``mecs.ml.datasets_external`` are run by hand via
the CLI (``python -m mecs.ml.datasets_external``) and are kept out of the gate.
"""

from __future__ import annotations

import json
from pathlib import Path

from mecs.ml.dataset import RELATIONS, load_jsonl
from mecs.ml.datasets_external import (
    map_semeval_relation,
    map_wiki80_relation,
    semeval_row_to_example,
    strip_semeval_tags,
    wiki80_obj_to_example,
    write_jsonl,
)


def test_strip_semeval_tags_extracts_entities_and_clean_text():
    sentence = (
        "The system has its greatest application in an arrayed "
        "<e1>configuration</e1> of antenna <e2>elements</e2>."
    )
    text, e1, e2 = strip_semeval_tags(sentence)
    assert "<e1>" not in text and "</e2>" not in text
    assert "configuration" in text and "elements" in text
    assert e1 == "configuration"
    assert e2 == "elements"


def test_map_semeval_relation_targets_forensic_schema():
    # every mapped value is a real forensic relation
    for name in (
        "Component-Whole(e2,e1)",
        "Entity-Destination(e1,e2)",
        "Content-Container(e1,e2)",
        "Member-Collection(e1,e2)",
        "Cause-Effect(e1,e2)",
        "Other",
    ):
        assert map_semeval_relation(name) in RELATIONS
    # specific, documented mappings
    assert map_semeval_relation("Entity-Destination(e1,e2)") == "located_at"
    assert map_semeval_relation("Member-Collection(e1,e2)") == "associated_with"
    # unmapped / Other fall through to no_relation
    assert map_semeval_relation("Cause-Effect(e1,e2)") == "no_relation"
    assert map_semeval_relation("Other") == "no_relation"


def test_semeval_row_to_example_roundtrips_through_dataset():
    sentence = "The <e1>apples</e1> were put in the <e2>basket</e2>."
    ex = semeval_row_to_example(sentence, "Entity-Destination(e1,e2)")
    assert ex.subject == "apples"
    assert ex.object == "basket"
    assert "<e1>" not in ex.text
    assert ex.relation == "located_at"
    assert ex.relation in RELATIONS


def test_map_wiki80_relation_targets_forensic_schema():
    assert map_wiki80_relation("employer") == "employed_by"
    assert map_wiki80_relation("headquarters location") == "located_at"
    assert map_wiki80_relation("member of") == "associated_with"
    # a relation with no forensic analogue falls through
    assert map_wiki80_relation("composer") == "no_relation"
    assert map_wiki80_relation("director") == "no_relation"
    # never produces a label outside the schema
    assert map_wiki80_relation("totally unknown relation") in RELATIONS


def test_wiki80_obj_to_example_builds_text_from_tokens():
    obj = {
        "token": ["Acme", "Corp", "is", "based", "in", "Berlin", "."],
        "h": {"name": "Acme Corp", "pos": [0, 2]},
        "t": {"name": "Berlin", "pos": [5, 6]},
        "relation": "headquarters location",
    }
    ex = wiki80_obj_to_example(obj)
    assert ex.text == "Acme Corp is based in Berlin ."
    assert ex.subject == "Acme Corp"
    assert ex.object == "Berlin"
    assert ex.relation == "located_at"


def test_write_jsonl_then_load_jsonl_roundtrips(tmp_path: Path):
    examples = [
        semeval_row_to_example(
            "The <e1>apples</e1> were put in the <e2>basket</e2>.",
            "Entity-Destination(e1,e2)",
        ),
        wiki80_obj_to_example(
            {
                "token": ["Acme", "Corp", "is", "based", "in", "Berlin", "."],
                "h": {"name": "Acme Corp", "pos": [0, 2]},
                "t": {"name": "Berlin", "pos": [5, 6]},
                "relation": "headquarters location",
            }
        ),
    ]
    out = tmp_path / "external.jsonl"
    n = write_jsonl(examples, out)
    assert n == 2
    # the file is genuine JSON-lines
    lines = out.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["relation"] == "located_at"
    # and load_jsonl (used by training) reads it back identically
    loaded = load_jsonl(out)
    assert loaded == examples
