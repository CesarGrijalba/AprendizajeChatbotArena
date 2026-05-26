from __future__ import annotations

import re
from collections import Counter
from typing import Any

from ..db import get_conn
from ..config import MAX_RAG_CHUNKS

STOPWORDS = {
    "de", "la", "el", "los", "las", "un", "una", "unos", "unas", "y", "o", "a", "en", "con", "por", "para",
    "que", "se", "es", "son", "del", "al", "como", "su", "sus", "lo", "le", "les", "me", "mi", "mis", "tu", "tus",
    "cual", "cuál", "cuales", "cuáles", "qué", "que", "dime", "explica", "segun", "según", "documento", "archivo",
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "is", "are", "was", "were", "with", "as"
}

SUMMARY_TERMS = {
    "idea", "principal", "resumen", "resume", "resumir", "sintesis", "síntesis", "tema", "trata", "objetivo",
    "general", "conclusion", "conclusión", "proposito", "propósito", "contenido"
}


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-záéíóúñü0-9]{2,}", text.lower())
    return [t for t in tokens if t not in STOPWORDS]


def _is_summary_question(query: str) -> bool:
    tokens = set(tokenize(query))
    lowered = query.lower()
    return bool(tokens & SUMMARY_TERMS) or any(
        phrase in lowered for phrase in ["idea principal", "de qué trata", "de que trata", "resume", "resumen"]
    )


def search_repository(repository_id: int, query: str, limit: int | None = None) -> list[dict[str, Any]]:
    """Búsqueda liviana para RAG.

    Usa coincidencia tipo BM25 simple y, cuando la pregunta es amplia
    (idea principal/resumen/tema), agrega fragmentos iniciales de cada documento
    para darle al modelo título, presentación y contexto general.
    """
    limit = limit or MAX_RAG_CHUNKS
    q_tokens = tokenize(query)
    summary_question = _is_summary_question(query)

    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.content, c.document_id, c.chunk_index, d.filename
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.repository_id = ?
            ORDER BY c.document_id ASC, c.chunk_index ASC
            """,
            (repository_id,),
        ).fetchall()

    if not rows:
        return []

    scored_by_id: dict[int, dict[str, Any]] = {}
    q_counter = Counter(q_tokens)

    for row in rows:
        content = row["content"]
        c_tokens = tokenize(content)
        c_counter = Counter(c_tokens)
        if not c_counter:
            continue

        score = 0.0
        overlap = set(q_counter) & set(c_counter)
        matched_terms = sorted(overlap)
        for token in overlap:
            tf = c_counter[token]
            score += (tf * 2.2) / (tf + 1.2)
        score += 0.12 * len(overlap)

        # Preguntas globales necesitan algo de inicio/presentación del documento.
        if summary_question and row["chunk_index"] in (0, 1):
            score += 0.85 if row["chunk_index"] == 0 else 0.45

        if score <= 0 and not summary_question:
            continue

        if score > 0:
            scored_by_id[row["id"]] = {
                "chunk_id": row["id"],
                "document_id": row["document_id"],
                "chunk_index": row["chunk_index"],
                "filename": row["filename"],
                "content": content,
                "score": round(score, 4),
                "matched_terms": matched_terms,
            }

    scored = list(scored_by_id.values())

    # Si la pregunta es muy general y no hubo coincidencias suficientes, usa los primeros fragmentos.
    if summary_question and len(scored) < min(3, limit):
        for row in rows:
            if row["chunk_index"] <= 2 and row["id"] not in scored_by_id:
                scored.append(
                    {
                        "chunk_id": row["id"],
                        "document_id": row["document_id"],
                        "chunk_index": row["chunk_index"],
                        "filename": row["filename"],
                        "content": row["content"],
                        "score": 0.5,
                        "matched_terms": [],
                    }
                )
            if len(scored) >= limit:
                break

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:limit]


def build_context(chunks: list[dict[str, Any]], max_chars: int = 3800, max_chunk_chars: int = 750) -> str:
    """Construye un contexto compacto para no saturar modelos locales pequeños."""
    if not chunks:
        return ""

    parts: list[str] = []
    total = 0
    for i, chunk in enumerate(chunks, start=1):
        content = re.sub(r"\s+", " ", chunk["content"]).strip()
        if len(content) > max_chunk_chars:
            content = content[:max_chunk_chars].rsplit(" ", 1)[0] + "..."
        block = f"[Fuente {i}: {chunk['filename']} | fragmento {chunk.get('chunk_index', '?')} | score {chunk['score']}]\n{content}"
        if total + len(block) > max_chars:
            break
        parts.append(block)
        total += len(block)
    return "\n\n---\n\n".join(parts)
