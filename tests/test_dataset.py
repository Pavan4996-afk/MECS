from collections import Counter

from mecs.ml.dataset import RELATIONS, generate_synthetic, split_dataset


def test_generate_synthetic_is_deterministic_and_balanced():
    a = generate_synthetic(120, seed=42)
    b = generate_synthetic(120, seed=42)
    assert len(a) == 120
    assert [e.text for e in a] == [e.text for e in b]  # reproducible
    labels = Counter(e.relation for e in a)
    assert set(labels) == set(RELATIONS)  # every relation present
    # roughly balanced (each within a sensible band)
    assert all(count >= 120 // len(RELATIONS) - 2 for count in labels.values())


def test_each_example_contains_its_entities():
    for ex in generate_synthetic(60, seed=1):
        assert ex.subject in ex.text
        assert ex.object in ex.text


def test_split_is_stratified_and_reproducible():
    examples = generate_synthetic(300, seed=7)
    train1, val1, test1 = split_dataset(examples, seed=7)
    train2, val2, test2 = split_dataset(examples, seed=7)
    assert len(train1) + len(val1) + len(test1) == 300
    assert [e.text for e in test1] == [e.text for e in test2]  # reproducible
    # every relation appears in train
    assert {e.relation for e in train1} == set(RELATIONS)
