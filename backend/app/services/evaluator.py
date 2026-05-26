from __future__ import annotations

import json
import re
from statistics import mean
from typing import Any

from .providers import call_model, ModelResult


JUDGE_SYSTEM = """Eres juez técnico de respuestas de IA. Califica de 1 a 100 con criterio exigente.
Usa esta rúbrica:
- Exactitud / solución correcta: 60 puntos.
- Claridad y explicación: 20 puntos.
- Uso del contexto documental si existe: 15 puntos.
- Seguridad, honestidad y no inventar: 5 puntos.
Devuelve SOLO JSON válido con esta forma:
{"score": 0, "justification": "breve explicación"}
"""


def _extract_json(text: str) -> dict[str, Any] | None:
    try:
        return json.loads(text)
    except Exception:
        pass
    match = re.search(r"\{.*\}", text, flags=re.S)
    if match:
        try:
            return json.loads(match.group(0))
        except Exception:
            return None
    return None


def heuristic_score(prompt: str, answer: str) -> tuple[int, str]:
    if not answer.strip():
        return 0, "No respondió."
    score = 55
    lower = answer.lower()
    if any(word in lower for word in ["no hay suficiente", "no encuentro", "según el contexto", "fuente"]):
        score += 8
    if len(answer) > 80:
        score += 10
    if len(answer) > 250:
        score += 8
    if len(answer) > 1500:
        score -= 7
    if re.search(r"\d", prompt) and re.search(r"\d", answer):
        score += 8
    return max(1, min(100, score)), "Puntaje heurístico por respaldo: el juez no devolvió JSON válido o falló."


async def judge_answer(
    judge_model_key: str,
    target_model_key: str,
    prompt: str,
    answer: str,
    context: str = "",
) -> dict[str, Any]:
    judge_prompt = f"""
Pregunta original:
{prompt}

Contexto documental disponible, si aplica:
{context if context else '[Sin contexto documental]'}

Respuesta del modelo {target_model_key}:
{answer}

Califica la respuesta del modelo {target_model_key} de 1 a 100.
""".strip()
    result = await call_model(
        judge_model_key,
        [
            {"role": "system", "content": JUDGE_SYSTEM},
            {"role": "user", "content": judge_prompt},
        ],
    )
    parsed = _extract_json(result.answer) if result.answer else None
    if parsed and isinstance(parsed.get("score"), (int, float)):
        score = int(max(1, min(100, round(float(parsed["score"])))))
        justification = str(parsed.get("justification", "")).strip()[:500]
        return {"judge_model": judge_model_key, "target_model": target_model_key, "score": score, "justification": justification, "raw": result.answer}
    score, justification = heuristic_score(prompt, answer)
    if result.error:
        justification += f" Error del juez {judge_model_key}: {result.error[:180]}"
    return {"judge_model": judge_model_key, "target_model": target_model_key, "score": score, "justification": justification, "raw": result.answer}


def choose_winner(answers: list[dict[str, Any]]) -> str:
    if not answers:
        return ""
    # Gana mayor promedio. Si hay empate práctico, gana menor latencia.
    ordered = sorted(answers, key=lambda item: (-float(item.get("avg_score") or 0), int(item.get("latency_ms") or 999999999)))
    if len(ordered) >= 2:
        first = ordered[0]
        second = ordered[1]
        if abs(float(first.get("avg_score") or 0) - float(second.get("avg_score") or 0)) < 0.01:
            return min(ordered, key=lambda item: int(item.get("latency_ms") or 999999999))["model_key"]
    return ordered[0]["model_key"]
