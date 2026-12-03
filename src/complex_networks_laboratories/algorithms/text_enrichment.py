"""NLTK-based text preprocessing and institutional classification for collaboration networks."""

from functools import lru_cache

import networkx as nx
import nltk  # type: ignore[import-untyped]
from nltk import FreqDist, RegexpTokenizer, bigrams, pos_tag  # type: ignore[import-untyped]
from nltk.corpus import stopwords, wordnet  # type: ignore[import-untyped]
from nltk.stem import WordNetLemmatizer  # type: ignore[import-untyped]

COMMERCIAL_TOKENS: frozenset[str] = frozenset(
    {
        "ltd",
        "limited",
        "inc",
        "corp",
        "corporation",
        "pty",
        "co",
        "company",
        "holdings",
        "ventures",
        "llc",
        "plc",
        "ministry",
        "office",
        "department",
        "association",
        "society",
        "trust",
        "sport",
        "midwife",
        "surgeon",
        "practitioner",
        "anaesthetist",
        "psychiatrist",
    }
)

EDU_TOKENS: frozenset[str] = frozenset(
    {"university", "polytechnic", "school", "college", "academy", "wananga"}
)

_NLTK_RESOURCES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("corpora/stopwords",), "stopwords"),
    (("corpora/wordnet", "corpora/wordnet.zip"), "wordnet"),
    (("taggers/averaged_perceptron_tagger_eng",), "averaged_perceptron_tagger_eng"),
)

_TOKENIZER = RegexpTokenizer(r"\w+(?:-\w+)*")
_LEMMATIZER = WordNetLemmatizer()


def ensure_nltk_resources() -> None:
    """Download required NLTK corpora and taggers if not already cached locally."""
    for lookup_paths, package in _NLTK_RESOURCES:
        found = False
        for path in lookup_paths:
            try:
                nltk.data.find(path)
                found = True
                break
            except LookupError:
                continue
        if not found:
            nltk.download(package, quiet=True)


@lru_cache(maxsize=1)
def _get_stop_words() -> frozenset[str]:
    ensure_nltk_resources()
    return frozenset(stopwords.words("english"))


def to_wordnet_pos(tag: str) -> str:
    """Map a Penn Treebank POS tag to the corresponding WordNet POS constant."""
    if tag.startswith("J"):
        return str(wordnet.ADJ)
    if tag.startswith("V"):
        return str(wordnet.VERB)
    if tag.startswith("R"):
        return str(wordnet.ADV)
    return str(wordnet.NOUN)


def preprocess_name(name: str) -> tuple[list[str], list[tuple[str, str]], list[str]]:
    """Run the 5-step NLTK preprocessing pipeline on an institution name.

    Returns:
        A tuple of (lowercased tokens, POS-tagged tokens, lemmatized tokens).
    """
    stop_words = _get_stop_words()
    cleaned = [tok for tok in _TOKENIZER.tokenize(name) if any(ch.isalpha() for ch in tok)]
    filtered = [
        tok
        for tok in cleaned
        if tok.lower() not in stop_words and not (len(tok) == 1 and tok.lower() == "s")
    ]
    tagged: list[tuple[str, str]] = pos_tag(filtered)
    tokens_lower = [tok.lower() for tok in filtered]
    lemmas = [str(_LEMMATIZER.lemmatize(tok.lower(), to_wordnet_pos(tag))) for tok, tag in tagged]
    return tokens_lower, tagged, lemmas


def classify_institution(tokens_lower: list[str], lemmas: list[str]) -> tuple[bool, bool, str]:
    """Classify an institution into educational vs non-educational with conflict detection.

    Checks both pre-lemmatization lowercased tokens (so e.g. 'limited' is caught even if
    pos_tag turns it into 'limit') and lemmas.

    Returns:
        Tuple of (is_edu, is_conflict, edu_tier).
    """
    vocab = set(tokens_lower) | set(lemmas)
    name_bigrams = set(bigrams(lemmas))
    has_edu = bool(vocab & EDU_TOKENS) or ("institute", "technology") in name_bigrams
    has_commercial = bool(vocab & COMMERCIAL_TOKENS)

    if has_commercial:
        return False, has_edu, "other"

    if has_edu:
        if "university" in vocab:
            return True, False, "university"
        if "polytechnic" in vocab or ("institute", "technology") in name_bigrams:
            return True, False, "polytechnic"
        return True, False, "school_college"

    return False, False, "other"


def enrich_graph_with_edu_attributes(
    graph: nx.Graph,
) -> tuple[FreqDist, FreqDist, FreqDist, FreqDist]:
    """Enrich graph vertices with NLTK-derived educational attributes and collect n-gram stats.

    Adds ``is_edu``, ``is_conflict``, ``edu_tier``, ``lemmas``, and ``vocab`` to each node.

    Returns:
        Tuple of (fd_edu, fd_rest, bg_edu, bg_rest) FreqDist objects.
    """
    fd_edu: FreqDist = FreqDist()
    fd_rest: FreqDist = FreqDist()
    bg_edu: FreqDist = FreqDist()
    bg_rest: FreqDist = FreqDist()

    for _node_id, data in graph.nodes(data=True):
        tokens_lower, _tagged, lemmas = preprocess_name(data["name"])
        is_edu, is_conflict, edu_tier = classify_institution(tokens_lower, lemmas)

        data["is_edu"] = is_edu
        data["is_conflict"] = is_conflict
        data["edu_tier"] = edu_tier
        data["lemmas"] = lemmas
        data["vocab"] = set(tokens_lower) | set(lemmas)

        if is_edu:
            fd_edu.update(lemmas)
            bg_edu.update(bigrams(lemmas))
        else:
            fd_rest.update(lemmas)
            bg_rest.update(bigrams(lemmas))

    return fd_edu, fd_rest, bg_edu, bg_rest
