from mecs.infrastructure.nlp import SpacyEntityExtractor


def test_spacy_extractor_finds_org():
    spans = SpacyEntityExtractor().extract("Reyes signed for Vantage Holdings in Lisbon.")
    assert any(label == "ORG" and "Vantage" in text for text, label, _s, _e in spans)
    for text, label, start, end in spans:
        assert isinstance(text, str) and isinstance(label, str)
        assert 0 <= start < end
