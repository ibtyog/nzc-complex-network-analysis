"""Graph algorithms module (shortest paths, Eulerian analysis, maximum flow, text enrichment)."""

from complex_networks_laboratories.algorithms.semantic_analysis import (
    BOILERPLATE_TOKENS,
    enrich_graph_with_semantic_attributes,
    extract_bigram_collocations,
    profile_louvain_communities,
    wordnet_wup_similarity,
)
from complex_networks_laboratories.algorithms.text_enrichment import (
    COMMERCIAL_TOKENS,
    EDU_TOKENS,
    classify_institution,
    enrich_graph_with_edu_attributes,
    ensure_nltk_resources,
    preprocess_name,
    to_wordnet_pos,
)

__all__ = [
    "BOILERPLATE_TOKENS",
    "COMMERCIAL_TOKENS",
    "EDU_TOKENS",
    "classify_institution",
    "enrich_graph_with_edu_attributes",
    "enrich_graph_with_semantic_attributes",
    "ensure_nltk_resources",
    "extract_bigram_collocations",
    "preprocess_name",
    "profile_louvain_communities",
    "to_wordnet_pos",
    "wordnet_wup_similarity",
]
