"""Graph algorithms module (shortest paths, Eulerian analysis, maximum flow, text enrichment)."""

from complex_networks_laboratories.algorithms.text_enrichment import (
    EDU_TOKENS,
    SAFETY_TOKENS,
    classify_institution,
    enrich_graph_with_edu_attributes,
    ensure_nltk_resources,
    preprocess_name,
    to_wordnet_pos,
)

__all__ = [
    "EDU_TOKENS",
    "SAFETY_TOKENS",
    "classify_institution",
    "enrich_graph_with_edu_attributes",
    "ensure_nltk_resources",
    "preprocess_name",
    "to_wordnet_pos",
]
