from __future__ import annotations

import re
from typing import Any

import scipy.sparse as sp
from sklearn.feature_extraction.text import TfidfVectorizer

from mecs.application.ports import Embedder
from mecs.ml.dataset import RelationExample

_SUBJ_TOKEN = "SUBJPLACEHOLDER"
_OBJ_TOKEN = "OBJPLACEHOLDER"

TRIGGERS: list[str] = [
    "director at",
    "works at",
    "employee of",
    "wired",
    "transferred",
    "payment to",
    "met with",
    "called",
    "emailed",
    "seen at",
    "based in",
    "located at",
    "associated with",
    "linked to",
    "ties to",
]


class RelationFeaturizer:
    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder
        self._word_tfidf: TfidfVectorizer | None = None
        self._char_tfidf: TfidfVectorizer | None = None

    @staticmethod
    def mask_entities(text: str, subject: str, obj: str) -> str:
        """Replace the first occurrence of each entity with a placeholder so
        the model learns the relation PATTERN, not the names."""
        masked = re.sub(re.escape(subject), _SUBJ_TOKEN, text, count=1, flags=re.IGNORECASE)
        masked = re.sub(re.escape(obj), _OBJ_TOKEN, masked, count=1, flags=re.IGNORECASE)
        return masked

    @property
    def is_fitted(self) -> bool:
        return self._word_tfidf is not None and self._char_tfidf is not None

    def _masked_corpus(self, examples: list[RelationExample]) -> list[str]:
        return [self.mask_entities(ex.text, ex.subject, ex.object) for ex in examples]

    def fit_transform(self, examples: list[RelationExample]) -> sp.csr_matrix:
        corpus = self._masked_corpus(examples)
        self._word_tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=60000)
        self._char_tfidf = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=60000
        )
        word = self._word_tfidf.fit_transform(corpus)
        char = self._char_tfidf.fit_transform(corpus)
        dense = sp.csr_matrix(self.vectorize_many(examples))
        return sp.hstack([word, char, dense], format="csr")

    def transform_many(self, examples: list[RelationExample]) -> sp.csr_matrix:
        if self._word_tfidf is None or self._char_tfidf is None:
            raise RuntimeError("featurizer is not fitted")
        corpus = self._masked_corpus(examples)
        word = self._word_tfidf.transform(corpus)
        char = self._char_tfidf.transform(corpus)
        dense = sp.csr_matrix(self.vectorize_many(examples))
        return sp.hstack([word, char, dense], format="csr")

    def transform_one(self, text: str, subject: str, obj: str) -> sp.csr_matrix:
        example = RelationExample(text, subject, obj, "no_relation")
        return self.transform_many([example])

    def vectorizer_state(self) -> dict[str, Any]:
        return {"word": self._word_tfidf, "char": self._char_tfidf}

    def restore_vectorizer_state(self, state: dict[str, Any]) -> None:
        self._word_tfidf = state["word"]
        self._char_tfidf = state["char"]

    def feature_names_surface(self) -> list[str]:
        return [*TRIGGERS, "subj_before_obj", "words_between"]

    def _surface(self, text: str, subject: str, obj: str) -> list[float]:
        lower = text.lower()
        flags = [1.0 if trig in lower else 0.0 for trig in TRIGGERS]
        s_pos = text.find(subject)
        o_pos = text.find(obj)
        subj_before = 1.0 if (s_pos != -1 and o_pos != -1 and s_pos < o_pos) else 0.0
        if s_pos != -1 and o_pos != -1:
            lo, hi = sorted((s_pos, o_pos))
            words_between = len(text[lo:hi].split())
        else:
            words_between = 0
        return [*flags, subj_before, min(words_between, 10) / 10.0]

    def vectorize(self, text: str, subject: str, obj: str) -> list[float]:
        embedding = self._embedder.encode([text])[0]
        return [*embedding, *self._surface(text, subject, obj)]

    def vectorize_many(self, examples: list[RelationExample]) -> list[list[float]]:
        embeddings = self._embedder.encode([ex.text for ex in examples])
        return [
            [*emb, *self._surface(ex.text, ex.subject, ex.object)]
            for emb, ex in zip(embeddings, examples, strict=True)
        ]
