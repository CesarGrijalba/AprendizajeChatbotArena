from __future__ import annotations

import ast
import asyncio
import json
import operator
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from .. import config


@dataclass
class ModelInfo:
    key: str
    display_name: str
    provider: str
    model: str
    type: str
    configured: bool
    local: bool
    daily_use: str
    strengths: str
    weaknesses: str
    requirements: str


@dataclass
class ModelResult:
    model_key: str
    answer: str
    latency_ms: int
    error: str = ""


ALLOWED_MATH_NODES = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Constant,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.Pow,
    ast.Mod,
    ast.USub,
    ast.UAdd,
    ast.Load,
)

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_eval_math(expr: str) -> float | int | None:
    expr = expr.strip().replace("×", "*").replace("x", "*").replace("X", "*")
    if not re.fullmatch(r"[0-9+\-*/(). %]+", expr):
        return None
    try:
        tree = ast.parse(expr, mode="eval")
        for node in ast.walk(tree):
            if not isinstance(node, ALLOWED_MATH_NODES):
                return None
        return _eval_node(tree.body)
    except Exception:
        return None


def _eval_node(node: ast.AST) -> float | int:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp):
        return OPS[type(node.op)](_eval_node(node.left), _eval_node(node.right))
    if isinstance(node, ast.UnaryOp):
        return OPS[type(node.op)](_eval_node(node.operand))
    raise ValueError("Operación no permitida")


def get_models() -> list[ModelInfo]:
    return [
        ModelInfo(
            key="demo-local",
            display_name="Demo local inteligente",
            provider="local",
            model="rule-based-demo",
            type="chat",
            configured=True,
            local=True,
            daily_use="Pruebas sin internet ni llaves API",
            strengths="Siempre funciona; permite probar interfaz, historial, RAG y arena",
            weaknesses="No es un LLM real; calidad limitada",
            requirements="Ninguno",
        ),
        ModelInfo(
            key="ollama-llama32-1b",
            display_name="Ollama Llama 3.2 1B",
            provider="ollama",
            model=config.OLLAMA_MODEL_1,
            type="chat",
            configured=bool(config.OLLAMA_BASE_URL),
            local=True,
            daily_use="Consultas rápidas locales y privadas",
            strengths="Corre local, bajo consumo, útil con 8 GB RAM",
            weaknesses="Menos preciso que modelos grandes; puede razonar limitado",
            requirements="Ollama instalado y modelo descargado",
        ),
        ModelInfo(
            key="ollama-gemma-2b",
            display_name="Ollama Gemma 2B",
            provider="ollama",
            model=config.OLLAMA_MODEL_2,
            type="chat",
            configured=bool(config.OLLAMA_BASE_URL),
            local=True,
            daily_use="Respuestas generales locales en equipo modesto",
            strengths="Liviano, privado, buena base para comparar local vs nube",
            weaknesses="Puede ser más lento o menos completo según CPU/RAM",
            requirements="Ollama instalado y modelo descargado",
        ),
        ModelInfo(
            key="ollama-qwen-small",
            display_name="Ollama Qwen pequeño",
            provider="ollama",
            model=config.OLLAMA_MODEL_3,
            type="chat",
            configured=bool(config.OLLAMA_BASE_URL),
            local=True,
            daily_use="Modelo pequeño para pruebas rápidas",
            strengths="Muy liviano para equipos de 8 GB RAM",
            weaknesses="Menor profundidad; respuestas más simples",
            requirements="Ollama instalado y modelo descargado",
        ),
        ModelInfo(
            key="gemini-flash-lite",
            display_name="Gemini Flash Lite",
            provider="gemini",
            model=config.GEMINI_MODEL,
            type="chat",
            configured=bool(config.GEMINI_API_KEY),
            local=False,
            daily_use="Buen equilibrio entre velocidad, costo/free tier y calidad",
            strengths="Contexto amplio, respuestas sólidas, buena velocidad",
            weaknesses="Depende de internet/API key/cuotas; el free tier puede cambiar",
            requirements="GEMINI_API_KEY",
        ),
        ModelInfo(
            key="groq-fast",
            display_name="Groq rápido",
            provider="groq",
            model=config.GROQ_MODEL,
            type="chat",
            configured=bool(config.GROQ_API_KEY),
            local=False,
            daily_use="Competencias por velocidad y respuestas generales",
            strengths="Muy baja latencia en modelos soportados",
            weaknesses="Cuotas por cuenta; nombres de modelos pueden cambiar",
            requirements="GROQ_API_KEY",
        ),
        ModelInfo(
            key="openrouter-free",
            display_name="OpenRouter Free Router",
            provider="openrouter",
            model=config.OPENROUTER_MODEL,
            type="chat",
            configured=bool(config.OPENROUTER_API_KEY),
            local=False,
            daily_use="Probar muchos modelos gratuitos desde un solo endpoint",
            strengths="Variedad alta; una sola integración para muchos modelos",
            weaknesses="El modelo gratuito asignado puede variar; cuotas variables",
            requirements="OPENROUTER_API_KEY",
        ),
    ]


def get_model(key: str) -> ModelInfo:
    for model in get_models():
        if model.key == key:
            return model
    raise KeyError(f"Modelo no registrado: {key}")


def messages_to_prompt(messages: list[dict[str, str]]) -> str:
    return "\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages)


async def call_model(model_key: str, messages: list[dict[str, str]]) -> ModelResult:
    model = get_model(model_key)
    start = time.perf_counter()
    try:
        if model.provider == "local":
            answer = await _call_demo(messages)
        elif model.provider == "ollama":
            answer = await _call_ollama(model.model, messages)
        elif model.provider == "gemini":
            answer = await _call_gemini(model.model, messages)
        elif model.provider == "groq":
            answer = await _call_openai_compatible(
                base_url="https://api.groq.com/openai/v1/chat/completions",
                api_key=config.GROQ_API_KEY,
                model=model.model,
                messages=messages,
            )
        elif model.provider == "openrouter":
            answer = await _call_openai_compatible(
                base_url="https://openrouter.ai/api/v1/chat/completions",
                api_key=config.OPENROUTER_API_KEY,
                model=model.model,
                messages=messages,
                extra_headers={
                    "HTTP-Referer": "http://localhost:5173",
                    "X-Title": config.OPENROUTER_APP_NAME,
                },
            )
        else:
            raise RuntimeError(f"Proveedor no soportado: {model.provider}")
        latency_ms = int((time.perf_counter() - start) * 1000)
        return ModelResult(model_key=model_key, answer=answer, latency_ms=latency_ms)
    except Exception as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        return ModelResult(model_key=model_key, answer="", latency_ms=latency_ms, error=str(exc))


async def _call_demo(messages: list[dict[str, str]]) -> str:
    await asyncio.sleep(0.15)
    last = messages[-1]["content"] if messages else ""

    # Primero atiende modo documental. El contexto puede contener números de score
    # y no queremos confundirlos con preguntas matemáticas.
    if "contexto documental recuperado" in last.lower() or "contexto documental" in last.lower():
        context_match = re.search(r"CONTEXTO DOCUMENTAL RECUPERADO:\n(.+?)\n\nTAREA:", last, flags=re.I | re.S)
        context = context_match.group(1) if context_match else last
        clean = re.sub(r"\[Fuente [^\]]+\]", "", context)
        clean = re.sub(r"score \d+(?:\.\d+)?", "", clean, flags=re.I)
        clean = re.sub(r"\s+", " ", clean).strip()
        sentences = re.split(r"(?<=[.!?])\s+", clean)
        selected = [sentence.strip() for sentence in sentences if len(sentence.strip()) > 50][:4]
        if not selected:
            selected = [clean[:500]] if clean else []
        if selected:
            bullets = "\n".join(f"- {s[:280]}" for s in selected)
            return (
                "Según los fragmentos recuperados del repositorio, la idea central se puede sintetizar así:\n"
                f"{bullets}\n\n"
                "En resumen, el documento se enfoca en explicar el tema principal usando la información del archivo cargado. "
                "Fuentes usadas: repositorio local recuperado."
            )
        return "No encontré evidencia suficiente en el repositorio para responder con seguridad."

    expr_candidates = re.findall(r"[0-9][0-9+\-*/xX(). %]+[0-9)]", last)
    for expr in expr_candidates:
        result = _safe_eval_math(expr)
        if result is not None:
            if isinstance(result, float) and result.is_integer():
                result = int(result)
            return f"Resultado calculado: {result}. Apliqué prioridad de operaciones antes de sumar/restar."

    return (
        "Soy el modelo demo local. Sirvo para probar la aplicación sin llaves API: historial, carga de archivos, "
        "modo aprendizaje y arena comparativa. Para respuestas reales, activa Ollama, Gemini, Groq u OpenRouter."
    )


async def _call_ollama(model: str, messages: list[dict[str, str]]) -> str:
    url = f"{config.OLLAMA_BASE_URL.rstrip('/')}/api/chat"
    payload = {"model": model, "messages": messages, "stream": False}
    async with httpx.AsyncClient(timeout=config.REQUEST_TIMEOUT_SECONDS) as client:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        data = response.json()
    return data.get("message", {}).get("content", "").strip()


async def _call_gemini(model: str, messages: list[dict[str, str]]) -> str:
    if not config.GEMINI_API_KEY:
        raise RuntimeError("Falta GEMINI_API_KEY en backend/.env")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={config.GEMINI_API_KEY}"
    system_text = ""
    contents: list[dict[str, Any]] = []
    for m in messages:
        if m["role"] == "system":
            system_text += m["content"] + "\n"
        else:
            role = "user" if m["role"] == "user" else "model"
            contents.append({"role": role, "parts": [{"text": m["content"]}]})
    payload: dict[str, Any] = {"contents": contents}
    if system_text.strip():
        payload["systemInstruction"] = {"parts": [{"text": system_text.strip()}]}
    async with httpx.AsyncClient(timeout=config.REQUEST_TIMEOUT_SECONDS) as client:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        data = response.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError(f"Gemini no devolvió candidatos: {data}")
    parts = candidates[0].get("content", {}).get("parts", [])
    return "\n".join(part.get("text", "") for part in parts).strip()


async def _call_openai_compatible(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    extra_headers: dict[str, str] | None = None,
) -> str:
    if not api_key:
        raise RuntimeError("Falta API key para este proveedor en backend/.env")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    payload = {"model": model, "messages": messages, "temperature": 0.2}
    async with httpx.AsyncClient(timeout=config.REQUEST_TIMEOUT_SECONDS) as client:
        response = await client.post(base_url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
    return data["choices"][0]["message"]["content"].strip()


def configured_model_keys() -> list[str]:
    return [m.key for m in get_models() if m.configured]
