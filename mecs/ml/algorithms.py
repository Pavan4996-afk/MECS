from __future__ import annotations

import itertools
import math
import re
from typing import TYPE_CHECKING

import networkx as nx

from mecs.application.labels import humanize, plural
from mecs.application.ports import Embedder
from mecs.domain.entities import Entity, RelationshipCandidate
from mecs.ml.sentences import entities_in, split_sentences

if TYPE_CHECKING:
    from mecs.ml.classifier import RelationClassifier

_ROLES = (
    "director", "officer", "manager", "employee", "accountant", "analyst",
    "partner", "executive", "consultant", "clerk", "agent", "broker", "banker",
    "lawyer", "attorney", "founder", "president", "chairman", "secretary",
    "treasurer", "auditor", "adjuster", "engineer", "contractor", "supervisor",
    "controller", "cashier", "teller", "ceo", "cfo", "coo",
)
# trigger phrases → relation label. Longer phrases first so "met with" wins
# over "met"; matched on WORD BOUNDARIES (substring matching fired "met" inside
# "metal" and "wired" inside "rewired").
_RULES: dict[str, tuple[str, ...]] = {
    "employed_by": (
        "works at", "works for", "worked at", "worked for", "employed by",
        "employed at", "employee of",
        *(f"{role} {prep}" for role in _ROLES for prep in ("at", "of", "for")),
    ),
    "transacted_with": (
        "sent funds", "sent money", "funds to", "payment to", "payments to",
        "wired", "transferred", "paid", "deposited", "remitted", "siphoned",
    ),
    "contacted": (
        "met with", "spoke with", "spoke to", "wrote to", "met", "called",
        "phoned", "telephoned", "contacted", "emailed", "texted", "messaged",
    ),
}
_TRIGGER_RES: dict[str, re.Pattern[str]] = {
    relation: re.compile(
        r"\b(?:" + "|".join(re.escape(t) for t in triggers) + r")\b", re.IGNORECASE
    )
    for relation, triggers in _RULES.items()
}


def _quote(sentence: str, limit: int = 200) -> str:
    """The source sentence, quoted — every edge cites what it rests on."""
    s = " ".join(sentence.split())
    return f'"{s if len(s) <= limit else s[: limit - 1] + "…"}"'


def _ordered_pairs(entities: list[Entity]) -> list[tuple[Entity, Entity]]:
    return [(a, b) for a, b in itertools.permutations(entities, 2) if a.text != b.text]


class RuleAlgorithm:
    """Directional, precision-oriented trigger matching.

    For each trigger occurrence in a sentence, the candidate links the entity
    immediately *before* the trigger (subject) to the entity immediately *after*
    it (object). This requires the trigger to sit BETWEEN the pair and encodes
    direction, instead of emitting an edge for every entity pair in any sentence
    that merely contains a trigger somewhere.
    """

    name = "rule"

    def find(self, text: str, entities: list[Entity]) -> list[RelationshipCandidate]:
        out: list[RelationshipCandidate] = []
        seen: set[tuple[str, str, str]] = set()
        for sent_text, start, end in split_sentences(text):
            # entity spans relative to the sentence, left-to-right
            spans = sorted(
                (
                    (e.start_char - start, e.end_char - start, e)
                    for e in entities_in(start, end, entities)
                ),
                key=lambda t: (t[0], t[1]),
            )
            for relation, pattern in _TRIGGER_RES.items():
                for match in pattern.finditer(sent_text):
                    subject = _nearest_before(spans, match.start())
                    obj = _nearest_after(spans, match.end())
                    if subject is None or obj is None or subject.text == obj.text:
                        continue
                    key = (subject.text, relation, obj.text)
                    if key in seen:
                        continue
                    seen.add(key)
                    out.append(
                        RelationshipCandidate(
                            subject=subject.text,
                            relation=relation,
                            object=obj.text,
                            confidence=0.8,
                            algorithm=self.name,
                            evidence=(
                                f'{_quote(sent_text)} — key phrase '
                                f'"{match.group(0).lower()}"'
                            ),
                        )
                    )
        return out


def _nearest_before(
    spans: list[tuple[int, int, Entity]], position: int
) -> Entity | None:
    """The entity that ends closest to (but at/before) ``position``."""
    found: Entity | None = None
    for _s0, s1, entity in spans:
        if s1 <= position:
            found = entity
        else:
            break
    return found


def _nearest_after(
    spans: list[tuple[int, int, Entity]], position: int
) -> Entity | None:
    """The first entity that starts at/after ``position``."""
    for s0, _s1, entity in spans:
        if s0 >= position:
            return entity
    return None


class CooccurrenceAlgorithm:
    name = "co-occurrence"

    def find(self, text: str, entities: list[Entity]) -> list[RelationshipCandidate]:
        sentences = split_sentences(text)
        total = max(len(sentences), 1)
        counts: dict[str, int] = {}
        pair_counts: dict[tuple[str, str], int] = {}
        example: dict[tuple[str, str], str] = {}
        for sent_text, start, end in sentences:
            present = sorted({e.text for e in entities_in(start, end, entities)})
            for name in present:
                counts[name] = counts.get(name, 0) + 1
            for a, b in itertools.combinations(present, 2):
                pair_counts[(a, b)] = pair_counts.get((a, b), 0) + 1
                example.setdefault((a, b), sent_text)
        out: list[RelationshipCandidate] = []
        for (a, b), c_ab in pair_counts.items():
            p_ab = c_ab / total
            p_a = counts[a] / total
            p_b = counts[b] / total
            pmi = math.log(p_ab / (p_a * p_b)) if p_a and p_b else 0.0
            confidence = 1 / (1 + math.exp(-pmi))
            detail = (
                f"Named together in {c_ab} of {plural(total, 'sentence')}, "
                f"e.g. {_quote(example[(a, b)])}"
            )
            out.append(
                RelationshipCandidate(a, "co_occurs_with", b, confidence, self.name, detail)
            )
        return out


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


_PROTOTYPES: dict[str, str] = {
    "employed_by": "A person is an employee or director of an organization.",
    "transacted_with": "A person transferred or wired money to an organization.",
    "contacted": "A person met with or called another person.",
}


class EmbeddingAlgorithm:
    name = "embedding"

    def __init__(self, embedder: Embedder, threshold: float = 0.35) -> None:
        self._embedder = embedder
        self._threshold = threshold
        self._relations = list(_PROTOTYPES.keys())
        self._proto_vecs: list[list[float]] | None = None

    def _prototypes(self) -> list[list[float]]:
        if self._proto_vecs is None:
            self._proto_vecs = self._embedder.encode(
                [_PROTOTYPES[r] for r in self._relations]
            )
        return self._proto_vecs

    def find(self, text: str, entities: list[Entity]) -> list[RelationshipCandidate]:
        proto_vecs = self._prototypes()
        out: list[RelationshipCandidate] = []
        for sent_text, start, end in split_sentences(text):
            in_sent = entities_in(start, end, entities)
            if len(in_sent) < 2:
                continue
            vec = self._embedder.encode([sent_text])[0]
            sims = [_cosine(vec, pv) for pv in proto_vecs]
            best = max(range(len(sims)), key=lambda i: sims[i])
            if sims[best] >= self._threshold:
                relation = self._relations[best]
                for subject, obj in _ordered_pairs(in_sent):
                    out.append(
                        RelationshipCandidate(
                            subject.text,
                            relation,
                            obj.text,
                            float(sims[best]),
                            self.name,
                            f"{_quote(sent_text)} — reads like "
                            f"\"{_PROTOTYPES[relation]}\" ({sims[best]:.0%} similar)",
                        )
                    )
        return out


_STRUCTURAL_FEATURES = frozenset({"subj_before_obj", "words_between"})


class ClassifierAlgorithm:
    name = "classifier"

    def __init__(
        self, classifier: RelationClassifier | None, threshold: float = 0.5
    ) -> None:
        self._clf = classifier
        self._threshold = threshold

    def find(self, text: str, entities: list[Entity]) -> list[RelationshipCandidate]:
        if self._clf is None:
            return []
        out: list[RelationshipCandidate] = []
        for sent_text, start, end in split_sentences(text):
            in_sent = entities_in(start, end, entities)
            for subject, obj in _ordered_pairs(in_sent):
                relation, prob = self._clf.predict(sent_text, subject.text, obj.text)
                if relation == "no_relation" or prob < self._threshold:
                    continue
                # Only trigger words are meaningful to a reader; structural
                # features (word order, distance) are model internals.
                cues = [
                    f for f in self._clf.top_features(sent_text, subject.text, obj.text)
                    if f not in _STRUCTURAL_FEATURES
                ]
                detail = (
                    f"{_quote(sent_text)} — the trained model reads this as "
                    f"\"{humanize(relation).lower()}\" ({prob:.0%})"
                )
                if cues:
                    detail += f"; cue words: {', '.join(cues)}"
                out.append(
                    RelationshipCandidate(
                        subject.text, relation, obj.text, prob, self.name, detail
                    )
                )
        return out


class GraphInferenceAlgorithm:
    name = "graph"

    def infer(self, candidates: list[RelationshipCandidate]) -> list[RelationshipCandidate]:
        graph = nx.Graph()
        for c in candidates:
            graph.add_edge(c.subject, c.object)
        out: list[RelationshipCandidate] = []
        seen: set[tuple[str, str]] = set()
        for a, b in itertools.combinations(sorted(graph.nodes), 2):
            if graph.has_edge(a, b):
                continue
            shared = sorted(set(graph.neighbors(a)) & set(graph.neighbors(b)))
            if shared and (a, b) not in seen:
                seen.add((a, b))
                out.append(
                    RelationshipCandidate(
                        a,
                        "associated_with",
                        b,
                        0.4,
                        self.name,
                        f"Inferred, not stated in any document: both are linked "
                        f"to {shared[0]}",
                    )
                )
        return out
