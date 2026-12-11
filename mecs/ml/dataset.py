from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

RELATIONS: list[str] = [
    "employed_by",
    "transacted_with",
    "contacted",
    "located_at",
    "associated_with",
    "no_relation",
]


@dataclass(frozen=True)
class RelationExample:
    text: str
    subject: str
    object: str
    relation: str


# Each template has a {s} subject slot and an {o} object slot and embeds the
# relation's trigger phrase so a trigger-aware featurizer has signal. no_relation
# templates deliberately contain no trigger phrase.
_TEMPLATES: dict[str, list[str]] = {
    "employed_by": [
        "{s}, a director at {o}, signed the filing.",
        "{s} works at {o} as a senior analyst.",
        "{s} is an employee of {o}.",
    ],
    "transacted_with": [
        "{s} wired funds to {o} last quarter.",
        "{s} transferred money to {o}.",
        "{s} made a payment to {o}.",
    ],
    "contacted": [
        "{s} met with {o} on Tuesday.",
        "{s} called {o} twice that week.",
        "{s} emailed {o} about the deal.",
    ],
    "located_at": [
        "{s} was seen at {o}.",
        "{s} is based in {o}.",
        "{s} was located at {o} that night.",
    ],
    "associated_with": [
        "{s} is associated with {o}.",
        "{s} is linked to {o} in the records.",
        "{s} has ties to {o}.",
    ],
    "no_relation": [
        "{s} and {o} both appear in the report.",
        "The summary lists {s} and {o} separately.",
        "{s} and {o} were noted by the analyst.",
    ],
}

_PEOPLE = [
    "Reyes", "Okafor", "Maya Chen", "D. Park", "Lena Voss", "Tomas Ruiz",
    "A. Bauer", "Priya Nair", "J. Calloway", "Sven Holm", "R. Mwangi", "Eva Stern",
]
_ORGS = [
    "Vantage Holdings", "Arden LLC", "Northwind Group", "Cedar Partners",
    "Halcyon Trust", "Meridian Bank", "Orbis Capital", "Stonegate Ltd",
]
_PLACES = [
    "Pier 9", "Lisbon", "the Harbor lot", "Berlin", "the Dockside office",
    "Geneva", "the Westbank depot", "Porto",
]


def generate_synthetic(n: int, seed: int) -> list[RelationExample]:
    rng = random.Random(seed)
    examples: list[RelationExample] = []
    for i in range(n):
        relation = RELATIONS[i % len(RELATIONS)]
        template = rng.choice(_TEMPLATES[relation])
        subject = rng.choice(_PEOPLE)
        if relation in ("employed_by", "transacted_with", "associated_with"):
            obj = rng.choice(_ORGS)
        elif relation == "located_at":
            obj = rng.choice(_PLACES)
        else:
            obj = rng.choice([p for p in _PEOPLE if p != subject])
        text = template.format(s=subject, o=obj)
        examples.append(RelationExample(text, subject, obj, relation))
    rng.shuffle(examples)
    return examples


def split_dataset(
    examples: list[RelationExample],
    seed: int,
    ratios: tuple[float, float, float] = (0.7, 0.15, 0.15),
) -> tuple[list[RelationExample], list[RelationExample], list[RelationExample]]:
    rng = random.Random(seed)
    by_relation: dict[str, list[RelationExample]] = {}
    for ex in examples:
        by_relation.setdefault(ex.relation, []).append(ex)

    train: list[RelationExample] = []
    val: list[RelationExample] = []
    test: list[RelationExample] = []
    for group in by_relation.values():
        shuffled = group[:]
        rng.shuffle(shuffled)
        n = len(shuffled)
        n_train = max(1, int(n * ratios[0]))
        n_val = int(n * ratios[1])
        train.extend(shuffled[:n_train])
        val.extend(shuffled[n_train : n_train + n_val])
        test.extend(shuffled[n_train + n_val :])
    rng.shuffle(train)
    rng.shuffle(val)
    rng.shuffle(test)
    return train, val, test


def load_jsonl(path: Path) -> list[RelationExample]:
    """Load converted real datasets (e.g. SemEval-2010 Task 8, Wiki80).

    Each line is a JSON object with keys: text, subject, object, relation.
    """
    out: list[RelationExample] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        out.append(
            RelationExample(obj["text"], obj["subject"], obj["object"], obj["relation"])
        )
    return out
