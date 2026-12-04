"""NLTK WordNet semantic enrichment and network-text correlation analysis."""

from __future__ import annotations

from typing import Any

import networkx as nx
import numpy as np
from nltk import FreqDist  # type: ignore[import-untyped]
from nltk.collocations import (  # type: ignore[import-untyped]
    BigramAssocMeasures,
    BigramCollocationFinder,
)
from nltk.corpus import wordnet  # type: ignore[import-untyped]

from complex_networks_laboratories.algorithms.text_enrichment import (
    ensure_nltk_resources,
    preprocess_name,
    to_wordnet_pos,
)

# Legal suffixes and country identifiers filtered out so semantic similarity measures
# domain/topical closeness rather than shared boilerplate like "New Zealand" or "Ltd".
BOILERPLATE_TOKENS: frozenset[str] = frozenset(
    {
        "ltd",
        "limited",
        "limit",
        "inc",
        "pty",
        "co",
        "new",
        "zealand",
        "nz",
    }
)


def wordnet_wup_similarity(
    synsets_a: list[Any],
    synsets_b: list[Any],
    cache: dict[tuple[str, str], float] | None = None,
) -> float | None:
    """Compute symmetric best-match Wu-Palmer semantic similarity between two synset lists."""
    if not synsets_a or not synsets_b:
        return None

    local_cache = cache if cache is not None else {}

    def _pair_score(syn_a: Any, syn_b: Any) -> float:
        name_a, name_b = str(syn_a.name()), str(syn_b.name())
        key = (name_a, name_b) if name_a <= name_b else (name_b, name_a)
        if key not in local_cache:
            raw = syn_a.wup_similarity(syn_b)
            local_cache[key] = float(raw) if raw is not None else 0.0
        return local_cache[key]

    best_a = [max(_pair_score(a, b) for b in synsets_b) for a in synsets_a]
    best_b = [max(_pair_score(a, b) for a in synsets_a) for b in synsets_b]
    return 0.5 * (float(np.mean(best_a)) + float(np.mean(best_b)))


def enrich_graph_with_semantic_attributes(
    graph: nx.Graph,
    boilerplate: frozenset[str] = BOILERPLATE_TOKENS,
) -> dict[str, int]:
    """Enrich graph nodes and edges with NLTK content lemmas, WordNet synsets, and WuP similarity.

    Node attributes added:
        - ``content_lemmas``: lemmas excluding legal/country boilerplate
        - ``synsets``: first WordNet synset per content lemma (POS-aware)

    Edge attributes added:
        - ``wordnet_wup``: symmetric best-match Wu-Palmer similarity of ``synsets``

    Returns:
        Summary dictionary with node/edge coverage counts.
    """
    ensure_nltk_resources()

    for _node_id, data in graph.nodes(data=True):
        _tokens_lower, tagged, lemmas = preprocess_name(data["name"])
        content_lemmas: list[str] = []
        synsets: list[Any] = []

        for lem, (_tok, tag) in zip(lemmas, tagged, strict=True):
            if len(lem) <= 1 or lem in boilerplate:
                continue
            content_lemmas.append(lem)
            wn_pos = to_wordnet_pos(tag)
            candidates = wordnet.synsets(lem, pos=wn_pos) or wordnet.synsets(lem)
            if candidates:
                synsets.append(candidates[0])

        data["content_lemmas"] = content_lemmas
        data["synsets"] = synsets

    cache: dict[tuple[str, str], float] = {}
    edges_with_wup = 0
    for u, v, edata in graph.edges(data=True):
        wup = wordnet_wup_similarity(
            graph.nodes[u]["synsets"],
            graph.nodes[v]["synsets"],
            cache=cache,
        )
        edata["wordnet_wup"] = wup
        if wup is not None:
            edges_with_wup += 1

    nodes_with_synsets = sum(1 for _, d in graph.nodes(data=True) if d["synsets"])
    return {
        "total_nodes": graph.number_of_nodes(),
        "nodes_with_synsets": nodes_with_synsets,
        "total_edges": graph.number_of_edges(),
        "edges_with_wup": edges_with_wup,
    }


def extract_bigram_collocations(
    graph: nx.Graph,
    min_freq: int = 5,
    top_n: int = 12,
) -> tuple[
    list[tuple[tuple[str, str], float, int]],
    list[tuple[tuple[str, str], float, int]],
]:
    """Discover institutional bigram collocations via PMI and Likelihood Ratio."""
    documents = [data["content_lemmas"] for _, data in graph.nodes(data=True)]
    finder = BigramCollocationFinder.from_documents(documents)
    finder.apply_freq_filter(min_freq)
    measures = BigramAssocMeasures()

    pmi_top = [
        (bg, float(score), int(finder.ngram_fd[bg]))
        for bg, score in finder.score_ngrams(measures.pmi)[:top_n]
    ]
    lr_top = [
        (bg, float(score), int(finder.ngram_fd[bg]))
        for bg, score in finder.score_ngrams(measures.likelihood_ratio)[:top_n]
    ]
    return pmi_top, lr_top


def profile_louvain_communities(
    graph: nx.Graph,
    min_lemma_count: int = 4,
    top_lemmas: int = 6,
    top_hubs: int = 2,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Detect weighted Louvain communities and profile each by distinctive NLTK lemmas (lift)."""
    communities = sorted(
        nx.community.louvain_communities(graph, weight="weight", seed=seed),
        key=len,
        reverse=True,
    )
    global_df: FreqDist = FreqDist(
        lemma for _, data in graph.nodes(data=True) for lemma in set(data["content_lemmas"])
    )
    total_nodes = graph.number_of_nodes()

    profiles: list[dict[str, Any]] = []
    for cid, comm in enumerate(communities):
        comm_df: FreqDist = FreqDist(
            lemma for node in comm for lemma in set(graph.nodes[node]["content_lemmas"])
        )
        distinctive: list[tuple[str, int, float]] = []
        shares: dict[str, tuple[float, float]] = {}
        for lemma, count in comm_df.items():
            if count < min_lemma_count:
                continue
            p_in = count / len(comm)
            p_global = global_df[lemma] / total_nodes
            lift = p_in / p_global if p_global > 0 else 0.0
            distinctive.append((str(lemma), int(count), float(lift)))
            shares[str(lemma)] = (100.0 * p_in, 100.0 * p_global)
        distinctive.sort(key=lambda item: (item[2], item[1]), reverse=True)
        top_distinctive = distinctive[:top_lemmas]

        hubs = [
            (str(graph.nodes[h]["name"]), int(graph.degree[h]))
            for h in sorted(comm, key=lambda n: graph.degree[n], reverse=True)[:top_hubs]
        ]

        profiles.append(
            {
                "community_id": cid,
                "size": len(comm),
                "hubs": hubs,
                "distinctive_lemmas": top_distinctive,
                "lemma_shares": [(w, *shares[w]) for w, _, _ in top_distinctive],
            }
        )

    return profiles
