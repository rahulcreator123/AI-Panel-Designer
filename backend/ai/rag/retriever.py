from __future__ import annotations

import re
import sqlite3
from typing import Any

from backend.ai.rag.pdf_importer import DB_PATH


# Related terminology used in electrical engineering documents.
TOPIC_EXPANSIONS = {
    "breaker": [
        "breaker",
        "circuit breaker",
        "switchgear",
        "trip unit",
    ],
    "short_circuit": [
        "short circuit",
        "short-circuit",
        "prospective current",
        "fault current",
        "breaking capacity",
        "Icu",
        "Icn",
        "Ics",
        "Icw",
        "Icm",
    ],
    "coordination": [
        "coordination",
        "selectivity",
        "discrimination",
        "cascading",
        "backup protection",
    ],
    "busbar": [
        "busbar",
        "bus bar",
        "bus bars",
        "busway",
        "busbar trunking",
        "copper",
        "electrodynamic",
        "temperature rise",
        "cross section",
    ],
    "cable": [
        "cable",
        "conductor",
        "ampacity",
        "current carrying capacity",
        "cross-sectional area",
        "voltage drop",
        "overload",
    ],
    "earthing": [
        "earthing",
        "grounding",
        "protective conductor",
        "equipotential bonding",
        "touch voltage",
        "earth electrode",
    ],
}


def _tokens(text: str) -> list[str]:
    """Extract unique searchable terms."""
    found = re.findall(r"[A-Za-z0-9]+", text.lower())
    return list(dict.fromkeys(t for t in found if len(t) >= 2))


def _quoted(token: str) -> str:
    return '"' + token.replace('"', '""') + '"'


def _build_search_plans(query: str) -> list[tuple[str, int, str]]:
    """
    Return FTS5 search expressions with priority:
    3 = all original terms
    2 = exact phrase
    1 = domain-specific expanded search
    0 = broad original-term fallback
    """
    tokens = _tokens(query)
    if not tokens:
        return []

    plans: list[tuple[str, int, str]] = []

    # All original query terms must occur.
    if len(tokens) >= 2:
        plans.append((
            " AND ".join(_quoted(t) for t in tokens),
            3,
            "all_terms",
        ))

    # Exact phrase search.
    phrase = " ".join(tokens)
    if len(tokens) >= 2:
        plans.append((
            '"' + phrase.replace('"', '""') + '"',
            2,
            "phrase",
        ))

    normalized = query.lower()
    expansion_terms: list[str] = []

    # Circuit-breaker and short-circuit terminology.
    if any(x in normalized for x in (
        "breaker", "short circuit", "short-circuit",
        "fault current", "breaking capacity", "icu", "icn"
    )):
        expansion_terms.extend(TOPIC_EXPANSIONS["breaker"])
        expansion_terms.extend(TOPIC_EXPANSIONS["short_circuit"])

    # Protection coordination terminology.
    if any(x in normalized for x in (
        "coordination", "selectivity", "discrimination",
        "cascading", "backup protection"
    )):
        expansion_terms.extend(TOPIC_EXPANSIONS["coordination"])

    # Busbar terminology.
    if any(x in normalized for x in (
        "busbar", "bus bar", "busway", "bus-bar"
    )):
        expansion_terms.extend(TOPIC_EXPANSIONS["busbar"])

    # Cable sizing terminology.
    if any(x in normalized for x in (
        "cable", "conductor", "ampacity", "voltage drop"
    )):
        expansion_terms.extend(TOPIC_EXPANSIONS["cable"])

    # Earthing terminology.
    if any(x in normalized for x in (
        "earth", "earthing", "grounding", "bonding"
    )):
        expansion_terms.extend(TOPIC_EXPANSIONS["earthing"])

    expansion_terms = list(dict.fromkeys(
        t for t in expansion_terms if len(t) >= 2
    ))

    if expansion_terms:
        # Search for any related engineering term.
        expanded_expression = " OR ".join(
            _quoted(t) for t in expansion_terms
        )
        plans.append((
            expanded_expression,
            1,
            "domain_expansion",
        ))

    # Broad fallback: any original query term.
    if len(tokens) >= 2:
        plans.append((
            " OR ".join(_quoted(t) for t in tokens),
            0,
            "any_original_term",
        ))

    # Remove duplicate FTS expressions.
    unique_plans = []
    seen = set()

    for expression, priority, strategy in plans:
        if expression not in seen:
            seen.add(expression)
            unique_plans.append((expression, priority, strategy))

    return unique_plans


def retrieve_knowledge(
    query: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """
    Retrieve engineering passages using SQLite FTS5.

    Uses original terms, exact phrase search, domain terminology
    expansion, and a broad fallback. Duplicate passages are removed.
    This is keyword retrieval, not semantic/vector search.
    """
    if not query or not query.strip():
        return []

    limit = max(1, min(int(limit), 20))
    tokens = _tokens(query)
    plans = _build_search_plans(query)

    if not plans:
        return []

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    results: dict[tuple[str, int, int], dict[str, Any]] = {}

    try:
        sql = """
            SELECT
                d.filename,
                c.page_number,
                c.chunk_number,
                c.content,
                bm25(chunks_fts) AS relevance
            FROM chunks_fts
            JOIN chunks c ON c.id = chunks_fts.rowid
            JOIN documents d ON d.id = c.document_id
            WHERE chunks_fts MATCH ?
            ORDER BY relevance
            LIMIT ?
        """

        for expression, priority, strategy in plans:
            try:
                rows = conn.execute(
                    sql,
                    (expression, max(limit * 3, 10)),
                ).fetchall()
            except sqlite3.OperationalError:
                # An invalid or unsupported FTS expression must not
                # prevent other search strategies from running.
                continue

            for row in rows:
                key = (
                    row["filename"],
                    row["page_number"],
                    row["chunk_number"],
                )

                content = row["content"]
                content_lower = content.lower()

                # Count original query terms found in this passage.
                matched_terms = [
                    token for token in tokens
                    if re.search(
                        r"(?<![a-z0-9])" + re.escape(token) +
                        r"(?![a-z0-9])",
                        content_lower,
                    )
                ]

                candidate = {
                    "filename": row["filename"],
                    "page": row["page_number"],
                    "chunk": row["chunk_number"],
                    "content": content,
                    "relevance": float(row["relevance"]),
                    "matched_terms": matched_terms,
                    "match_count": len(matched_terms),
                    "search_strategy": strategy,
                    "search_priority": priority,
                }

                previous = results.get(key)

                if previous is None:
                    results[key] = candidate
                else:
                    # Keep the strongest search strategy for this passage.
                    old_score = (
                        previous["search_priority"],
                        previous["match_count"],
                        -previous["relevance"],
                    )
                    new_score = (
                        candidate["search_priority"],
                        candidate["match_count"],
                        -candidate["relevance"],
                    )

                    if new_score > old_score:
                        results[key] = candidate

        ranked = sorted(
            results.values(),
            key=lambda item: (
                -item["search_priority"],
                -item["match_count"],
                item["relevance"],
            ),
        )

        return ranked[:limit]

    finally:
        conn.close()
