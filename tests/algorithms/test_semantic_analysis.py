from complex_networks_laboratories.algorithms import (
    enrich_graph_with_semantic_attributes,
    extract_bigram_collocations,
    profile_louvain_communities,
)
from complex_networks_laboratories.graph.loader import load_graph


def test_semantic_enrichment_collocations_and_louvain_on_nz_graph() -> None:
    graph = load_graph()
    summary = enrich_graph_with_semantic_attributes(graph)

    assert summary["total_nodes"] == 1511
    assert summary["nodes_with_synsets"] > 1250
    assert summary["edges_with_wup"] > 3000

    pmi_top, lr_top = extract_bigram_collocations(graph, min_freq=5, top_n=5)
    assert len(pmi_top) == 5
    assert len(lr_top) == 5

    profiles = profile_louvain_communities(graph, seed=42)
    assert len(profiles) >= 5
    assert profiles[0]["size"] > 100
    assert len(profiles[0]["distinctive_lemmas"]) > 0
    assert len(profiles[0]["lemma_shares"]) == len(profiles[0]["distinctive_lemmas"])
    assert "top_raw_lemmas" not in profiles[0]
