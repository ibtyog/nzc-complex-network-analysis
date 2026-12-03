from collections import Counter

from complex_networks_laboratories.algorithms import (
    classify_institution,
    enrich_graph_with_edu_attributes,
    preprocess_name,
    to_wordnet_pos,
)
from complex_networks_laboratories.graph.loader import load_graph


def test_to_wordnet_pos() -> None:
    assert to_wordnet_pos("JJ") == "a"
    assert to_wordnet_pos("VBD") == "v"
    assert to_wordnet_pos("RB") == "r"
    assert to_wordnet_pos("NNP") == "n"


def test_preprocess_name_strips_stopwords_and_lemmatizes() -> None:
    tokens_lower, tagged, lemmas = preprocess_name(
        "Royal New Zealand College of General Practitioners"
    )
    assert "of" not in tokens_lower
    assert len(tagged) == len(tokens_lower)
    assert "practitioner" in lemmas


def test_classify_institution_variants_and_conflicts() -> None:
    for name, expected in [
        ("University of Auckland", (True, False, "university")),
        ("Manukau Institute of Technology", (True, False, "polytechnic")),
        ("St Margaret's College", (True, False, "school_college")),
        ("Eli Lilly and Company (New Zealand) Limited", (False, False, "other")),
        ("New Zealand College of Midwives", (False, True, "other")),
        ("New Zealand Academy of Sport", (False, True, "other")),
    ]:
        tokens_lower, _tagged, lemmas = preprocess_name(name)
        assert classify_institution(tokens_lower, lemmas) == expected


def test_enrich_graph_with_edu_attributes() -> None:
    graph = load_graph()
    fd_edu, fd_rest, bg_edu, bg_rest = enrich_graph_with_edu_attributes(graph)

    edu_count = sum(1 for _, d in graph.nodes(data=True) if d["is_edu"])
    conflict_count = sum(1 for _, d in graph.nodes(data=True) if d["is_conflict"])
    tiers = Counter(d["edu_tier"] for _, d in graph.nodes(data=True))

    assert edu_count == 73
    assert conflict_count == 6
    assert tiers["university"] == 8
    assert tiers["polytechnic"] == 12
    assert tiers["school_college"] == 53
    assert tiers["other"] == 1438
    assert fd_edu["college"] == 28
    assert fd_rest["ltd"] == 389
    assert bg_edu[("institute", "technology")] == 9
    assert bg_rest[("new", "zealand")] == 174
