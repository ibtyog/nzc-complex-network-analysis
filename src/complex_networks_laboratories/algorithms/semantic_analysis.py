"""NLTK WordNet semantic enrichment and network-text correlation analysis."""

from __future__ import annotations

import random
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


def lemma_jaccard_similarity(lemmas_a: list[str], lemmas_b: list[str]) -> float | None:
    """Compute Jaccard similarity between two lists of lemmas."""
    set_a, set_b = set(lemmas_a), set(lemmas_b)
    if not set_a or not set_b:
        return None
    return len(set_a & set_b) / len(set_a | set_b)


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
    """Enrich graph nodes and edges with NLTK lemmas, POS tags, WordNet synsets, and similarities.

    Node attributes added:
        - ``lemmas``: all lemmatized tokens
        - ``pos_tags``: Penn Treebank POS-tagged tokens
        - ``content_lemmas``: lemmas excluding legal/country boilerplate
        - ``synsets``: first WordNet synset per content lemma (POS-aware)
        - ``mean_neighbor_wup``: mean Wu-Palmer similarity to directly connected neighbors

    Edge attributes added:
        - ``lemma_jaccard``: Jaccard similarity of ``content_lemmas``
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

        data["lemmas"] = lemmas
        data["pos_tags"] = tagged
        data["content_lemmas"] = content_lemmas
        data["synsets"] = synsets

    cache: dict[tuple[str, str], float] = {}
    edges_with_wup = 0
    for u, v, edata in graph.edges(data=True):
        edata["lemma_jaccard"] = lemma_jaccard_similarity(
            graph.nodes[u]["content_lemmas"],
            graph.nodes[v]["content_lemmas"],
        )
        wup = wordnet_wup_similarity(
            graph.nodes[u]["synsets"],
            graph.nodes[v]["synsets"],
            cache=cache,
        )
        edata["wordnet_wup"] = wup
        if wup is not None:
            edges_with_wup += 1

    for node in graph.nodes():
        neighbor_sims = [
            float(graph[node][nb]["wordnet_wup"])
            for nb in graph.neighbors(node)
            if graph[node][nb]["wordnet_wup"] is not None
        ]
        graph.nodes[node]["mean_neighbor_wup"] = (
            float(np.mean(neighbor_sims)) if neighbor_sims else None
        )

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
    use_content_lemmas: bool = False,
) -> tuple[
    list[tuple[tuple[str, str], float, int]],
    list[tuple[tuple[str, str], float, int]],
]:
    """Discover institutional bigram collocations using NLTK PMI and Likelihood Ratio."""
    attr = "content_lemmas" if use_content_lemmas else "lemmas"
    documents = [data[attr] for _, data in graph.nodes(data=True)]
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


def evaluate_semantic_homophily(
    graph: nx.Graph,
    n_permutations: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare lexical and WordNet semantic similarity of edges against random non-edges."""
    rng = random.Random(seed)
    nodes_list = list(graph.nodes())
    target_pairs = graph.number_of_edges()

    non_edges: list[tuple[Any, Any]] = []
    seen: set[tuple[Any, Any]] = set()
    while len(non_edges) < target_pairs:
        u, v = rng.sample(nodes_list, 2)
        pair = (u, v) if u < v else (v, u)
        if not graph.has_edge(u, v) and pair not in seen:
            seen.add(pair)
            non_edges.append(pair)

    cache: dict[tuple[str, str], float] = {}

    edge_jaccard = np.array(
        [
            float(d["lemma_jaccard"])
            for _, _, d in graph.edges(data=True)
            if d["lemma_jaccard"] is not None
        ],
        dtype=float,
    )
    rand_jaccard = np.array(
        [
            sim
            for u, v in non_edges
            if (
                sim := lemma_jaccard_similarity(
                    graph.nodes[u]["content_lemmas"],
                    graph.nodes[v]["content_lemmas"],
                )
            )
            is not None
        ],
        dtype=float,
    )

    edge_wup = np.array(
        [
            float(d["wordnet_wup"])
            for _, _, d in graph.edges(data=True)
            if d["wordnet_wup"] is not None
        ],
        dtype=float,
    )
    rand_wup = np.array(
        [
            sim
            for u, v in non_edges
            if (
                sim := wordnet_wup_similarity(
                    graph.nodes[u]["synsets"],
                    graph.nodes[v]["synsets"],
                    cache=cache,
                )
            )
            is not None
        ],
        dtype=float,
    )

    obs_diff = float(edge_wup.mean() - rand_wup.mean())
    se = float(np.sqrt(edge_wup.var(ddof=1) / len(edge_wup) + rand_wup.var(ddof=1) / len(rand_wup)))
    z_score = obs_diff / se if se > 0 else 0.0

    pooled = np.concatenate([edge_wup, rand_wup])
    n_edges_wup = len(edge_wup)
    np_rng = np.random.default_rng(seed)
    exceed = 0
    for _ in range(n_permutations):
        perm = np_rng.permutation(pooled)
        if float(perm[:n_edges_wup].mean() - perm[n_edges_wup:].mean()) >= obs_diff:
            exceed += 1
    p_value = (exceed + 1) / (n_permutations + 1)

    return {
        "edge_jaccard": edge_jaccard,
        "rand_jaccard": rand_jaccard,
        "edge_wup": edge_wup,
        "rand_wup": rand_wup,
        "wup_diff": obs_diff,
        "wup_z_score": z_score,
        "wup_p_value": p_value,
    }


def similarity_by_shortest_path_distance(
    graph: nx.Graph,
    sample_sources: int = 80,
    seed: int = 42,
) -> dict[str, list[float]]:
    """Compute WordNet Wu-Palmer similarity grouped by shortest-path distance in the LCC."""
    components: list[set[Any]] = [set(comp) for comp in nx.connected_components(graph)]
    lcc_nodes = list(sorted(components, key=len, reverse=True)[0])
    sub = graph.subgraph(lcc_nodes)

    buckets: dict[str, list[float]] = {
        "1": [
            float(d["wordnet_wup"])
            for _, _, d in sub.edges(data=True)
            if d["wordnet_wup"] is not None
        ],
        "2": [],
        "3": [],
        "4": [],
        "5+": [],
    }

    rng = random.Random(seed)
    sources = rng.sample(lcc_nodes, min(sample_sources, len(lcc_nodes)))
    cache: dict[tuple[str, str], float] = {}
    visited_pairs: set[tuple[Any, Any]] = set()

    for src in sources:
        lengths = nx.single_source_shortest_path_length(sub, src)
        for dst, dist in lengths.items():
            if dist <= 1:
                continue
            pair = (src, dst) if src < dst else (dst, src)
            if pair in visited_pairs:
                continue
            visited_pairs.add(pair)
            sim = wordnet_wup_similarity(
                graph.nodes[src]["synsets"],
                graph.nodes[dst]["synsets"],
                cache=cache,
            )
            if sim is None:
                continue
            key = "5+" if dist >= 5 else str(dist)
            buckets[key].append(sim)

    return buckets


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
                "top_raw_lemmas": [(str(w), int(c)) for w, c in comm_df.most_common(top_lemmas)],
            }
        )

    return profiles
