from complex_networks_laboratories.algorithms import (
    enrich_graph_with_semantic_attributes,
    evaluate_semantic_homophily,
    extract_bigram_collocations,
    lemma_jaccard_similarity,
    profile_louvain_communities,
    similarity_by_shortest_path_distance,
)
from complex_networks_laboratories.graph.loader import load_graph


def test_lemma_jaccard_similarity() -> None:
    assert lemma_jaccard_similarity(["medical", "centre"], ["medical", "clinic"]) == 1 / 3
    assert lemma_jaccard_similarity(["university"], ["hospital"]) == 0.0
    assert lemma_jaccard_similarity([], ["university"]) is None


def test_semantic_enrichment_and_homophily_on_nz_graph() -> None:
    graph = load_graph()
    summary = enrich_graph_with_semantic_attributes(graph)

    assert summary["total_nodes"] == 1511
    assert summary["nodes_with_synsets"] > 1250
    assert summary["edges_with_wup"] > 3000

    pmi_top, lr_top = extract_bigram_collocations(graph, min_freq=5, top_n=5)
    assert len(pmi_top) == 5
    assert len(lr_top) == 5

    homophily = evaluate_semantic_homophily(graph, n_permutations=200, seed=42)
    assert homophily["wup_diff"] > 0.04
    assert homophily["wup_z_score"] > 10.0
    assert homophily["wup_p_value"] < 0.01

    dist_buckets = similarity_by_shortest_path_distance(graph, sample_sources=30, seed=42)
    assert len(dist_buckets["1"]) > 3000
    assert len(dist_buckets["2"]) > 100

    profiles = profile_louvain_communities(graph, seed=42)
    assert len(profiles) >= 5
    assert profiles[0]["size"] > 100
    assert len(profiles[0]["distinctive_lemmas"]) > 0
