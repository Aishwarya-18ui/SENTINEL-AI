"""Hybrid TF-IDF, keyword, and metadata similarity retriever for SRE runbooks."""

from __future__ import annotations

from collections import Counter
import math
import re
from typing import Iterable

from rag.document_loader import RunbookDocument


_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "into",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "their",
        "this",
        "to",
        "was",
        "were",
        "when",
        "with",
    }
)


def tokenize(text: str) -> list[str]:
    """Normalize text into lowercase alphanumeric/hyphenated tokens without stopwords."""
    raw_tokens = re.findall(r"[a-z0-9][a-z0-9_\-]*", text.lower())
    tokens: list[str] = []
    for token in raw_tokens:
        if token in _STOPWORDS or len(token) <= 1:
            continue
        tokens.append(token)
        # Also index sub-parts of hyphenated/underscored identifiers (e.g. "api-gateway")
        if "-" in token or "_" in token:
            for part in re.split(r"[-_]+", token):
                if len(part) > 1 and part not in _STOPWORDS:
                    tokens.append(part)
    return tokens


class HybridRetriever:
    """Combines weighted TF-IDF cosine similarity with tag, category, and service boosts."""

    def __init__(self, documents: Iterable[RunbookDocument]) -> None:
        self.documents: list[RunbookDocument] = list(documents)
        self._idf: dict[str, float] = {}
        self._doc_vectors: list[dict[str, float]] = []
        self._doc_norms: list[float] = []
        self._doc_tag_tokens: list[set[str]] = []
        self._doc_tags_lower: list[tuple[str, ...]] = []
        self._doc_service_lower: list[str] = []
        self._doc_category_lower: list[str] = []
        self._build_index()

    def _document_tokens(self, doc: RunbookDocument) -> list[str]:
        """Build weighted token list emphasizing title, symptoms, tags, and service."""
        weighted_parts = [
            f"{doc.title} " * 3,
            f"{' '.join(doc.symptoms)} " * 3,
            f"{' '.join(doc.tags)} " * 2,
            f"{doc.service} " * 2,
            f"{doc.category} " * 2,
            doc.content,
        ]
        return tokenize(" ".join(weighted_parts))

    def _build_index(self) -> None:
        n_docs = len(self.documents)
        if n_docs == 0:
            return

        doc_tfs: list[Counter[str]] = []
        df: Counter[str] = Counter()

        for doc in self.documents:
            tokens = self._document_tokens(doc)
            tf = Counter(tokens)
            doc_tfs.append(tf)
            df.update(tf.keys())
            self._doc_tag_tokens.append(set(tokenize(" ".join(doc.tags))))
            self._doc_tags_lower.append(tuple(tag.lower() for tag in doc.tags))
            self._doc_service_lower.append(doc.service.lower())
            self._doc_category_lower.append(doc.category.lower())

        self._idf = {
            term: math.log((n_docs + 1) / (freq + 1)) + 1.0
            for term, freq in df.items()
        }

        for tf in doc_tfs:
            total = sum(tf.values()) or 1
            vec = {
                term: (count / total) * self._idf.get(term, 1.0)
                for term, count in tf.items()
            }
            norm = math.sqrt(sum(val * val for val in vec.values())) or 1.0
            self._doc_vectors.append(vec)
            self._doc_norms.append(norm)

    def _build_query_vector(
        self, query_tokens: list[str]
    ) -> tuple[dict[str, float], float]:
        if not query_tokens or not self._doc_vectors:
            return {}, 1.0

        q_tf = Counter(query_tokens)
        q_total = sum(q_tf.values()) or 1
        q_vec = {
            term: (count / q_total) * self._idf[term]
            for term, count in q_tf.items()
            if term in self._idf
        }
        if not q_vec:
            return {}, 1.0

        q_norm = math.sqrt(sum(val * val for val in q_vec.values())) or 1.0
        return q_vec, q_norm

    def score(
        self,
        query: str,
        category: str | None = None,
        service: str | None = None,
    ) -> list[tuple[RunbookDocument, float, dict[str, float]]]:
        """Score and rank all runbooks against an incident query and optional filters."""
        query_tokens = tokenize(query)
        query_token_set = set(query_tokens)
        query_lower = query.lower()
        cat_lower = category.lower() if category else None
        svc_lower = service.lower() if service else None
        q_vec, q_norm = self._build_query_vector(query_tokens)

        results: list[tuple[RunbookDocument, float, dict[str, float]]] = []
        for idx, doc in enumerate(self.documents):
            if q_vec:
                doc_vec = self._doc_vectors[idx]
                dot = sum(val * doc_vec.get(term, 0.0) for term, val in q_vec.items())
                tfidf_score = dot / (q_norm * self._doc_norms[idx])
            else:
                tfidf_score = 0.0

            tag_tokens = self._doc_tag_tokens[idx]
            tag_overlap = (
                len(query_token_set & tag_tokens) / len(tag_tokens)
                if tag_tokens
                else 0.0
            )

            # Bonus if exact symptom phrase or service identifier appears in query
            phrase_bonus = 0.0
            if self._doc_service_lower[idx] in query_lower:
                phrase_bonus += 0.20
            if any(tag in query_lower for tag in self._doc_tags_lower[idx]):
                phrase_bonus += 0.10

            metadata_bonus = 0.0
            if cat_lower and self._doc_category_lower[idx] == cat_lower:
                metadata_bonus += 0.20
            if svc_lower and self._doc_service_lower[idx] == svc_lower:
                metadata_bonus += 0.30

            final_score = round(
                (0.55 * tfidf_score) + (0.25 * tag_overlap) + phrase_bonus + metadata_bonus,
                4,
            )
            breakdown = {
                "tfidf_cosine": round(tfidf_score, 4),
                "tag_overlap": round(tag_overlap, 4),
                "phrase_bonus": round(phrase_bonus, 4),
                "metadata_bonus": round(metadata_bonus, 4),
            }
            results.append((doc, final_score, breakdown))

        results.sort(key=lambda item: item[1], reverse=True)
        return results
