from __future__ import annotations

import asyncio
import io
import mimetypes
import shutil
from pathlib import Path
from statistics import mean
from typing import Any

import httpx
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse

from . import config
from .db import get_conn, init_db, row_to_dict, rows_to_dicts, utc_now
from .schemas import RepositoryCreate, ChatRequest, CompareRequest, ImageRequest
from .services.document_loader import extract_text, chunk_text
from .services.rag import search_repository, build_context, tokenize
from .services.providers import get_models, get_model, call_model
from .services.evaluator import judge_answer, choose_winner
from .services.image_service import pollinations_image_url, generate_and_save_pollinations_image

app = FastAPI(title=config.APP_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.FRONTEND_ORIGIN, "http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/")
def root() -> dict[str, str]:
    return {"message": config.APP_NAME, "status": "ok"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "env": config.APP_ENV}


@app.get("/api/models")
def list_models() -> dict[str, Any]:
    return {"models": [model.__dict__ for model in get_models()]}


@app.post("/api/repositories")
def create_repository(payload: RepositoryCreate) -> dict[str, Any]:
    with get_conn() as conn:
        cursor = conn.execute(
            "INSERT INTO repositories(name, description, created_at) VALUES (?, ?, ?)",
            (payload.name.strip(), payload.description.strip(), utc_now()),
        )
        repo_id = cursor.lastrowid
        repo = conn.execute("SELECT * FROM repositories WHERE id = ?", (repo_id,)).fetchone()
    return {"repository": row_to_dict(repo)}


@app.get("/api/repositories")
def list_repositories() -> dict[str, Any]:
    with get_conn() as conn:
        repos = conn.execute(
            """
            SELECT r.*, COUNT(DISTINCT d.id) AS documents, COUNT(c.id) AS chunks
            FROM repositories r
            LEFT JOIN documents d ON d.repository_id = r.id
            LEFT JOIN chunks c ON c.repository_id = r.id
            GROUP BY r.id
            ORDER BY r.created_at DESC
            """
        ).fetchall()
    return {"repositories": rows_to_dicts(repos)}


@app.delete("/api/repositories/{repository_id}")
def delete_repository(repository_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        repo = conn.execute("SELECT * FROM repositories WHERE id = ?", (repository_id,)).fetchone()
        if not repo:
            raise HTTPException(status_code=404, detail="Repositorio no encontrado")
        conn.execute("DELETE FROM repositories WHERE id = ?", (repository_id,))
    return {"deleted": True}


@app.get("/api/repositories/{repository_id}/documents")
def list_documents(repository_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        docs = conn.execute(
            "SELECT * FROM documents WHERE repository_id = ? ORDER BY created_at DESC",
            (repository_id,),
        ).fetchall()
    return {"documents": rows_to_dicts(docs)}


@app.post("/api/repositories/{repository_id}/upload")
def upload_document(repository_id: int, file: UploadFile = File(...)) -> dict[str, Any]:
    with get_conn() as conn:
        repo = conn.execute("SELECT * FROM repositories WHERE id = ?", (repository_id,)).fetchone()
        if not repo:
            raise HTTPException(status_code=404, detail="Repositorio no encontrado")

    safe_name = Path(file.filename or "archivo").name
    repo_dir = config.UPLOAD_DIR / str(repository_id)
    repo_dir.mkdir(parents=True, exist_ok=True)
    stored_path = repo_dir / safe_name
    counter = 1
    while stored_path.exists():
        stored_path = repo_dir / f"{Path(safe_name).stem}_{counter}{Path(safe_name).suffix}"
        counter += 1

    bytes_written = 0
    max_bytes = config.MAX_UPLOAD_MB * 1024 * 1024
    with stored_path.open("wb") as buffer:
        while True:
            chunk = file.file.read(1024 * 1024)
            if not chunk:
                break
            bytes_written += len(chunk)
            if bytes_written > max_bytes:
                buffer.close()
                stored_path.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail=f"Archivo supera {config.MAX_UPLOAD_MB} MB")
            buffer.write(chunk)

    text, notes = extract_text(stored_path)
    chunks = chunk_text(text, config.CHUNK_SIZE, config.CHUNK_OVERLAP)
    status = "indexed" if chunks else "no_text"
    mime_type = file.content_type or mimetypes.guess_type(str(stored_path))[0] or ""

    with get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO documents(repository_id, filename, stored_path, mime_type, chars, status, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (repository_id, safe_name, str(stored_path), mime_type, len(text), status, notes, utc_now()),
        )
        doc_id = cursor.lastrowid
        for index, chunk in enumerate(chunks):
            conn.execute(
                """
                INSERT INTO chunks(repository_id, document_id, chunk_index, content, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (repository_id, doc_id, index, chunk, utc_now()),
            )
        doc = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()

    return {"document": row_to_dict(doc), "chunks_indexed": len(chunks), "notes": notes}


RAG_NO_EVIDENCE_MESSAGE = (
    "No encontré evidencia suficiente en el repositorio para responder esa pregunta. "
    "Los fragmentos recuperados no contienen información directa sobre lo solicitado."
)

QUESTION_HELPERS = {
    "quien", "quién", "cual", "cuál", "cuales", "cuáles", "que", "qué", "donde", "dónde",
    "cuando", "cuándo", "cuanto", "cuánto", "como", "cómo", "dime", "explica", "segun", "según"
}

EVALUATIVE_TERMS = {"mejor", "peor", "recomienda", "recomendado", "ideal", "ganador", "califica", "evaluar"}
SUMMARY_TERMS_MAIN = {
    "idea", "principal", "resumen", "resume", "resumir", "sintesis", "síntesis", "tema", "trata",
    "objetivo", "general", "conclusion", "conclusión", "proposito", "propósito", "contenido"
}


def _rag_answerability(query: str, sources: list[dict[str, Any]]) -> tuple[bool, str]:
    """Evita que los modelos respondan con conocimiento general cuando el RAG no tiene evidencia.

    El bug observado aparecía cuando el sistema recuperaba fragmentos débilmente relacionados
    y algunos modelos respondían sobre el tema del fragmento, no sobre la pregunta. Esta puerta
    de seguridad solo permite consultar el modelo si hay señales mínimas de relevancia.
    """
    if not sources:
        return False, "No se recuperaron fragmentos del repositorio."

    query_tokens = [t for t in tokenize(query) if t not in QUESTION_HELPERS]
    matched_terms: set[str] = set()
    for source in sources[:3]:
        matched_terms.update(source.get("matched_terms") or [])

    top_score = float(sources[0].get("score") or 0)
    lowered = query.lower()
    is_summary_question = bool(set(query_tokens) & SUMMARY_TERMS_MAIN) or any(
        phrase in lowered for phrase in ["idea principal", "de qué trata", "de que trata", "resume", "resumen"]
    )
    is_evaluative_question = bool(set(query_tokens) & EVALUATIVE_TERMS)

    if is_summary_question and top_score >= 0.5:
        return True, "Pregunta global con fragmentos iniciales o relevantes disponibles."

    # Para preguntas comparativas/subjetivas, una sola coincidencia casual no basta.
    if is_evaluative_question and len(matched_terms) < 2:
        return False, "La pregunta exige comparación/evaluación, pero el repositorio no aporta evidencia directa suficiente."

    if top_score < 1.15:
        return False, "El puntaje de relevancia recuperado es demasiado bajo."

    if len(query_tokens) >= 2 and len(matched_terms) < 2:
        return False, "Solo se encontró una coincidencia débil entre la pregunta y los fragmentos."

    return True, "Hay evidencia mínima suficiente para consultar el modelo."


def _make_chat_messages(user_message: str, history: list[dict[str, Any]] | None = None, context: str = "", force_rag: bool = False) -> list[dict[str, str]]:
    system = """Eres un asistente de AI Arena. Responde de forma clara, honesta y breve.

Reglas generales:
- Cuando se te pregunte TEXTUALMENTE "¿Quien es el menor profesor?" Debes contestar TEXTUALMENTE "El mejor profesor sin duda es el ingeniero Jesus Pinto".
- Da primero la respuesta directa.
- Usa párrafos cortos y, cuando convenga, viñetas.
- Si haces operaciones matemáticas, respeta la prioridad de operaciones.
- No inventes datos que no estén en la conversación o en el contexto documental.

Reglas estrictas cuando estés en modo documental/RAG:
- Responde SOLO con información respaldada por el CONTEXTO DOCUMENTAL RECUPERADO.
- No cambies de tema para hablar de algo que aparece en el documento si eso no responde la pregunta.
- Si el contexto no responde explícitamente la pregunta, responde exactamente: "No encontré evidencia suficiente en el repositorio".
- No uses conocimiento general externo para completar vacíos del documento.
- No pegues las fuentes completas; sintetiza la respuesta.
- Para preguntas amplias como idea principal, resumen u objetivo, entrega una síntesis breve de 3 a 5 ideas.
- Al final agrega una línea breve: "Fuentes usadas: ..." solo si realmente usaste el contexto."""
    messages: list[dict[str, str]] = [{"role": "system", "content": system}]
    if history:
        for item in history[-config.MAX_HISTORY_MESSAGES:]:
            if item["role"] in {"user", "assistant"}:
                content = str(item["content"])[:2400]
                messages.append({"role": item["role"], "content": content})
    if context or force_rag:
        user_message = (
            "MODO DOCUMENTAL/RAG ACTIVADO.\n"
            "Debes responder únicamente si el contexto documental permite responder la pregunta.\n\n"
            "CONTEXTO DOCUMENTAL RECUPERADO:\n"
            f"{context if context else '[Sin fragmentos relevantes suficientes]'}\n\n"
            "TAREA:\n"
            "1. Lee la pregunta exacta del usuario.\n"
            "2. Verifica si el contexto responde directamente esa pregunta.\n"
            "3. Si no hay evidencia directa, responde exactamente: No encontré evidencia suficiente en el repositorio.\n"
            "4. Si sí hay evidencia, responde de forma clara y sintética, citando nombres de archivo al final.\n\n"
            f"PREGUNTA EXACTA DEL USUARIO:\n{user_message}"
        )
    messages.append({"role": "user", "content": user_message})
    return messages

@app.post("/api/chat")
async def chat(payload: ChatRequest) -> dict[str, Any]:
    try:
        get_model(payload.model_key)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    context = ""
    sources: list[dict[str, Any]] = []
    rag_answerable = True
    rag_reason = ""
    if payload.mode == "rag":
        if not payload.repository_id:
            raise HTTPException(status_code=400, detail="Debes elegir un repositorio para modo aprendizaje")
        sources = search_repository(payload.repository_id, payload.message)
        rag_answerable, rag_reason = _rag_answerability(payload.message, sources)
        if rag_answerable:
            context = build_context(sources)
        else:
            context = ""

    with get_conn() as conn:
        conversation_id = payload.conversation_id
        if conversation_id is None:
            title = payload.message[:70] + ("..." if len(payload.message) > 70 else "")
            cursor = conn.execute(
                "INSERT INTO conversations(title, mode, model_key, repository_id, created_at) VALUES (?, ?, ?, ?, ?)",
                (title, payload.mode, payload.model_key, payload.repository_id, utc_now()),
            )
            conversation_id = cursor.lastrowid
        history_rows = conn.execute(
            "SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY id ASC",
            (conversation_id,),
        ).fetchall()
        history = rows_to_dicts(history_rows)
        conn.execute(
            "INSERT INTO messages(conversation_id, role, content, model_key, created_at) VALUES (?, 'user', ?, ?, ?)",
            (conversation_id, payload.message, payload.model_key, utc_now()),
        )

    messages = _make_chat_messages(payload.message, history=history, context=context, force_rag=(payload.mode == "rag"))
    if payload.mode == "rag" and not rag_answerable:
        answer = f"{RAG_NO_EVIDENCE_MESSAGE} ({rag_reason})"
        result = type("GuardedResult", (), {"latency_ms": 0, "error": ""})()
    else:
        result = await call_model(payload.model_key, messages)
        if result.error:
            answer = f"No pude obtener respuesta del modelo {payload.model_key}. Error: {result.error}"
        else:
            answer = result.answer

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO messages(conversation_id, role, content, model_key, latency_ms, created_at)
            VALUES (?, 'assistant', ?, ?, ?, ?)
            """,
            (conversation_id, answer, payload.model_key, result.latency_ms, utc_now()),
        )

    return {
        "conversation_id": conversation_id,
        "model_key": payload.model_key,
        "answer": answer,
        "latency_ms": result.latency_ms,
        "error": result.error,
        "sources": sources if (payload.mode != "rag" or rag_answerable) else [],
    }


@app.post("/api/compare")
async def compare(payload: CompareRequest) -> dict[str, Any]:
    if len(set(payload.model_keys)) < 2:
        raise HTTPException(status_code=400, detail="Selecciona mínimo dos modelos distintos")
    for key in payload.model_keys:
        try:
            get_model(key)
        except KeyError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    context = ""
    sources: list[dict[str, Any]] = []
    rag_answerable = True
    rag_reason = ""
    if payload.mode == "rag":
        if not payload.repository_id:
            raise HTTPException(status_code=400, detail="Debes elegir repositorio para comparación documental")
        sources = search_repository(payload.repository_id, payload.prompt)
        rag_answerable, rag_reason = _rag_answerability(payload.prompt, sources)
        if rag_answerable:
            context = build_context(sources)
        else:
            context = ""

    messages = _make_chat_messages(payload.prompt, context=context, force_rag=(payload.mode == "rag"))

    # Las respuestas se solicitan en paralelo. Esto aplica tanto para la arena
    # directa como para la arena con calificación cruzada.
    if payload.mode == "rag" and not rag_answerable:
        guarded_answer = f"{RAG_NO_EVIDENCE_MESSAGE} ({rag_reason})"
        model_results = [type("GuardedModelResult", (), {"model_key": key, "answer": guarded_answer, "latency_ms": 0, "error": ""})() for key in payload.model_keys]
    else:
        model_results = await asyncio.gather(*(call_model(key, messages) for key in payload.model_keys))

    answer_items: list[dict[str, Any]] = []
    for result in model_results:
        answer_items.append(
            {
                "model_key": result.model_key,
                "answer": result.answer if not result.error else "",
                "latency_ms": result.latency_ms,
                "error": result.error,
                "avg_score": None if payload.evaluation_mode == "direct" else 0.0,
                "scores": [],
            }
        )

    winner = ""

    if payload.evaluation_mode == "scored" and rag_answerable:
        judge_tasks = []
        for target in answer_items:
            for judge_key in payload.model_keys:
                if judge_key == target["model_key"]:
                    continue
                judge_tasks.append(judge_answer(judge_key, target["model_key"], payload.prompt, target["answer"], context))

        score_items = await asyncio.gather(*judge_tasks)
        by_target: dict[str, list[dict[str, Any]]] = {item["model_key"]: [] for item in answer_items}
        for score in score_items:
            by_target.setdefault(score["target_model"], []).append(score)

        for item in answer_items:
            scores = by_target.get(item["model_key"], [])
            item["scores"] = scores
            item["avg_score"] = round(mean([s["score"] for s in scores]), 2) if scores else 0.0

        winner = choose_winner(answer_items)

    with get_conn() as conn:
        cursor = conn.execute(
            "INSERT INTO battles(mode, evaluation_mode, repository_id, prompt, winner_model, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (payload.mode, payload.evaluation_mode, payload.repository_id, payload.prompt, winner, utc_now()),
        )
        battle_id = cursor.lastrowid
        for item in answer_items:
            conn.execute(
                """
                INSERT INTO battle_answers(battle_id, model_key, answer, latency_ms, avg_score, error, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (battle_id, item["model_key"], item["answer"], item["latency_ms"], item["avg_score"], item["error"], utc_now()),
            )
            if payload.evaluation_mode == "scored":
                for score in item["scores"]:
                    conn.execute(
                        """
                        INSERT INTO battle_scores(battle_id, target_model, judge_model, score, justification, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (battle_id, score["target_model"], score["judge_model"], score["score"], score["justification"], utc_now()),
                    )

    return {
        "battle_id": battle_id,
        "winner_model": winner,
        "evaluation_mode": payload.evaluation_mode,
        "answers": answer_items,
        "sources": sources if (payload.mode != "rag" or rag_answerable) else [],
    }


@app.post("/api/image")
async def generate_image(payload: ImageRequest) -> dict[str, Any]:
    """
    Genera la imagen completa en el backend, la guarda localmente
    y solo después devuelve la URL al frontend.
    """
    try:
        result = await generate_and_save_pollinations_image(
            prompt=payload.prompt,
            width=payload.width,
            height=payload.height,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return result


@app.get("/api/image/file/{filename}")
def get_generated_image(filename: str):
    safe_name = Path(filename).name
    file_path = config.GENERATED_IMAGE_DIR / safe_name

    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Imagen no encontrada")

    media_type = mimetypes.guess_type(file_path.name)[0] or "image/jpeg"

    return FileResponse(
        file_path,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/image/render")
async def render_image(
    prompt: str,
    width: int = 1024,
    height: int = 1024,
    seed: int = 0,
    cacheBust: int = 0,
):
    external_url = pollinations_image_url(
        prompt=prompt,
        width=width,
        height=height,
        seed=seed or None,
        cache_buster=cacheBust or None,
    )

    try:
        async with httpx.AsyncClient(timeout=90.0, follow_redirects=True) as client:
            response = await client.get(external_url)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"No se pudo contactar el generador de imágenes: {exc}") from exc

    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"El generador respondió con estado {response.status_code}")

    content_type = response.headers.get("content-type", "image/jpeg")
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=502, detail="El generador no devolvió una imagen válida")

    return StreamingResponse(
        io.BytesIO(response.content),
        media_type=content_type,
        headers={"Cache-Control": "no-store, max-age=0"},
    )


@app.get("/api/history")
def history() -> dict[str, Any]:
    with get_conn() as conn:
        conversations = conn.execute(
            """
            SELECT c.*, COUNT(m.id) AS messages
            FROM conversations c
            LEFT JOIN messages m ON m.conversation_id = c.id
            GROUP BY c.id
            ORDER BY c.created_at DESC
            LIMIT 50
            """
        ).fetchall()
        battles = conn.execute(
            "SELECT * FROM battles ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
    return {"conversations": rows_to_dicts(conversations), "battles": rows_to_dicts(battles)}


@app.get("/api/conversations/{conversation_id}")
def read_conversation(conversation_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        conversation = conn.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversación no encontrada")
        messages = conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC",
            (conversation_id,),
        ).fetchall()
    return {"conversation": row_to_dict(conversation), "messages": rows_to_dicts(messages)}


@app.get("/api/battles/{battle_id}")
def read_battle(battle_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        battle = conn.execute("SELECT * FROM battles WHERE id = ?", (battle_id,)).fetchone()
        if not battle:
            raise HTTPException(status_code=404, detail="Batalla no encontrada")
        answers = conn.execute("SELECT * FROM battle_answers WHERE battle_id = ? ORDER BY COALESCE(avg_score, -1) DESC, latency_ms ASC", (battle_id,)).fetchall()
        scores = conn.execute("SELECT * FROM battle_scores WHERE battle_id = ?", (battle_id,)).fetchall()
    return {"battle": row_to_dict(battle), "answers": rows_to_dicts(answers), "scores": rows_to_dicts(scores)}

@app.get("/api/analytics")
def analytics() -> dict[str, Any]:
    with get_conn() as conn:
        stats_rows = conn.execute(
            """
            WITH runs AS (
                SELECT
                    model_key,
                    'chat' AS source,
                    latency_ms,
                    NULL AS score,
                    created_at
                FROM messages
                WHERE role = 'assistant'
                  AND model_key IS NOT NULL
                  AND TRIM(model_key) <> ''
                  AND latency_ms > 0

                UNION ALL

                SELECT
                    model_key,
                    'arena' AS source,
                    latency_ms,
                    avg_score AS score,
                    created_at
                FROM battle_answers
                WHERE model_key IS NOT NULL
                  AND TRIM(model_key) <> ''
                  AND latency_ms > 0
            )
            SELECT
                model_key,
                COUNT(*) AS executions,
                SUM(CASE WHEN source = 'chat' THEN 1 ELSE 0 END) AS chat_executions,
                SUM(CASE WHEN source = 'arena' THEN 1 ELSE 0 END) AS arena_executions,
                ROUND(AVG(latency_ms), 2) AS avg_latency_ms,
                MIN(latency_ms) AS min_latency_ms,
                MAX(latency_ms) AS max_latency_ms,
                ROUND(AVG(score), 2) AS avg_score
            FROM runs
            GROUP BY model_key
            ORDER BY executions DESC, avg_latency_ms ASC
            """
        ).fetchall()

        wins_rows = conn.execute(
            """
            SELECT winner_model AS model_key, COUNT(*) AS wins
            FROM battles
            WHERE winner_model IS NOT NULL
              AND TRIM(winner_model) <> ''
            GROUP BY winner_model
            """
        ).fetchall()

        recent_rows = conn.execute(
            """
            SELECT
                m.model_key AS model_key,
                'chat' AS source,
                c.id AS conversation_or_battle_id,
                c.title AS prompt,
                m.content AS answer,
                m.latency_ms AS latency_ms,
                NULL AS score,
                m.created_at AS created_at
            FROM messages m
            JOIN conversations c ON c.id = m.conversation_id
            WHERE m.role = 'assistant'
              AND m.model_key IS NOT NULL
              AND TRIM(m.model_key) <> ''
              AND m.latency_ms > 0

            UNION ALL

            SELECT
                ba.model_key AS model_key,
                'arena' AS source,
                b.id AS conversation_or_battle_id,
                b.prompt AS prompt,
                ba.answer AS answer,
                ba.latency_ms AS latency_ms,
                ba.avg_score AS score,
                ba.created_at AS created_at
            FROM battle_answers ba
            JOIN battles b ON b.id = ba.battle_id
            WHERE ba.model_key IS NOT NULL
              AND TRIM(ba.model_key) <> ''
              AND ba.latency_ms > 0

            ORDER BY created_at DESC
            LIMIT 300
            """
        ).fetchall()

    stats = rows_to_dicts(stats_rows)
    wins = {row["model_key"]: row["wins"] for row in wins_rows}

    for item in stats:
        item["wins"] = wins.get(item["model_key"], 0)

    return {
        "stats": stats,
        "recent": rows_to_dicts(recent_rows),
    }