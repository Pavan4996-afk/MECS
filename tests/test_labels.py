from mecs.application.labels import humanize, humanize_upper


def test_known_terms_map_to_plain_english():
    assert humanize("transacted_with") == "Transacted with"
    assert humanize("co_occurs_with") == "Co-occurs with"
    assert humanize("employed_by") == "Employed by"
    assert humanize("incriminating_language") == "Incriminating language"
    assert humanize("network_centrality") == "Network centrality"
    assert humanize("cooccurrence") == "Co-occurrence"
    assert humanize("classifier") == "Classifier"


def test_fallback_replaces_underscores_and_capitalizes():
    assert humanize("some_new_term") == "Some new term"
    assert humanize("plain") == "Plain"
    assert humanize("") == ""


def test_upper_variant():
    assert humanize_upper("incriminating_language") == "INCRIMINATING LANGUAGE"


def test_confidence_label_speaks_plain_english():
    from mecs.application.labels import confidence_label

    assert confidence_label(0.99) == "Very high confidence (99%)"
    assert confidence_label(0.72) == "High confidence (72%)"
    assert confidence_label(0.55) == "Moderate confidence (55%)"
    assert confidence_label(0.31) == "Low confidence (31%)"


def test_entity_label_translates_ner_codes():
    from mecs.application.labels import entity_label

    assert entity_label("PERSON") == "Person"
    assert entity_label("ORG") == "Organization"
    assert entity_label("GPE") == "Place"
    assert entity_label("LOC") == "Place"
    assert entity_label("DATE") == "Date"
    assert entity_label("MONEY") == "Money"
    assert entity_label("SOMETHING_NEW") == "Something new"  # fallback
