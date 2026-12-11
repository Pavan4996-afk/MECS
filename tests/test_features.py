from mecs.ml.features import TRIGGERS, RelationFeaturizer


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def test_vector_length_is_stable():
    feat = RelationFeaturizer(FakeEmbedder())
    vec = feat.vectorize("Reyes is a director at Vantage.", "Reyes", "Vantage")
    assert len(vec) == 4 + len(TRIGGERS) + 2


def test_trigger_flag_fires():
    feat = RelationFeaturizer(FakeEmbedder())
    vec = feat.vectorize("Reyes is a director at Vantage.", "Reyes", "Vantage")
    idx = TRIGGERS.index("director at")
    flag = vec[4 + idx]
    assert flag == 1.0


def test_vectorize_many_matches_single():
    feat = RelationFeaturizer(FakeEmbedder())
    from mecs.ml.dataset import RelationExample

    ex = RelationExample("Reyes wired funds to Vantage.", "Reyes", "Vantage", "transacted_with")
    batch = feat.vectorize_many([ex])
    assert batch[0] == feat.vectorize(ex.text, ex.subject, ex.object)
