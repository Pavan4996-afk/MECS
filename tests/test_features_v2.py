import scipy.sparse as sp

from mecs.ml.dataset import RelationExample
from mecs.ml.features import RelationFeaturizer


class FakeEmbedder:
    def encode(self, texts):
        return [[0.1, 0.2, 0.3] for _ in texts]


def _examples():
    return [
        RelationExample("Reyes wired money to Arden LLC.", "Reyes", "Arden LLC", "transacted_with"),
        RelationExample("Voss works at Meridian Bank.", "Voss", "Meridian Bank", "employed_by"),
        RelationExample("Holm met with Cross on Friday.", "Holm", "Cross", "contacted"),
        RelationExample("The warehouse is in Lisbon.", "warehouse", "Lisbon", "located_at"),
    ] * 3  # min_df headroom


def test_mask_entities_replaces_both_spans_case_insensitively():
    masked = RelationFeaturizer.mask_entities(
        "reyes wired money to ARDEN LLC.", "Reyes", "Arden LLC"
    )
    assert "SUBJPLACEHOLDER" in masked and "OBJPLACEHOLDER" in masked
    assert "reyes" not in masked.lower().replace("subjplaceholder", "")
    # absent entity leaves text unchanged
    assert RelationFeaturizer.mask_entities("no names here", "Reyes", "Arden") == "no names here"


def test_fit_transform_shapes_and_dense_tail():
    feat = RelationFeaturizer(FakeEmbedder())
    matrix = feat.fit_transform(_examples())
    assert sp.issparse(matrix)
    assert matrix.shape[0] == len(_examples())
    n_dense = 3 + len(feat.feature_names_surface())  # embedding + surface
    assert matrix.shape[1] > n_dense                  # tf-idf columns exist
    assert feat.is_fitted
    one = feat.transform_one("Reyes wired money to Arden LLC.", "Reyes", "Arden LLC")
    assert one.shape == (1, matrix.shape[1])


def test_vocabulary_is_built_from_fit_corpus_only():
    feat = RelationFeaturizer(FakeEmbedder())
    feat.fit_transform(_examples())
    before = feat.transform_one("Reyes wired money to Arden LLC.", "Reyes", "Arden LLC")
    # A word never seen at fit time must not change the width (no refit on transform).
    after = feat.transform_one("Xylophone quantum blockchain.", "Reyes", "Arden LLC")
    assert before.shape == after.shape


def test_state_round_trip():
    feat = RelationFeaturizer(FakeEmbedder())
    matrix = feat.fit_transform(_examples())
    clone = RelationFeaturizer(FakeEmbedder())
    clone.restore_vectorizer_state(feat.vectorizer_state())
    assert clone.is_fitted
    a = feat.transform_one("Reyes wired money to Arden LLC.", "Reyes", "Arden LLC")
    b = clone.transform_one("Reyes wired money to Arden LLC.", "Reyes", "Arden LLC")
    assert (a != b).nnz == 0
    assert matrix.shape[1] == a.shape[1]
