"""Relevance-based retrieval of personal memories.

Only memories that relate to the current request (plus a small core of relationships and
preferences) are put in front of the language model, to keep prompts small and private.
"""
from __future__ import annotations

import re
from typing import Any

from .db import Database
from .tools.builtin import RELATION_SYNONYMS, norm

CORE_KINDS = ("relationship", "preference", "vocabulary")


def _tokens(text: str) -> set[str]:
    # Split on spaces/punctuation only: \W would break Indic words at vowel signs (matras).
    return {t for t in re.split(r"[\s,.!?;:।|'\"()\[\]{}/\-]+", norm(text)) if len(t) > 1}


def relevant_memories(db: Database, query: str, limit: int = 12, include_core: bool = True) -> list[dict[str, Any]]:
    q = _tokens(query)
    # Expand relationship words so "बेटा" also finds "son" memories.
    for key, words in RELATION_SYNONYMS.items():
        if q & {norm(w) for w in words} or key in q:
            q |= {key} | {norm(w) for w in words}
    scored = []
    for m in db.query("SELECT * FROM memories ORDER BY updated_at DESC"):
        words = _tokens(m["content"] + " " + m["subject"] + " " + m["kind"])
        overlap = len(q & words)
        substring = any(len(t) > 3 and t in norm(m["content"]) for t in q)
        score = overlap * 2 + (1 if substring else 0)
        if include_core and m["kind"] in CORE_KINDS:
            score += 1
        if score:
            scored.append((score, m))
    scored.sort(key=lambda x: -x[0])
    return [m for _, m in scored[:limit]]
