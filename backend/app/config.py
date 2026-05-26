from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


APP_NAME = env("APP_NAME", "AI Chatbot Arena Local")
APP_ENV = env("APP_ENV", "local")
FRONTEND_ORIGIN = env("FRONTEND_ORIGIN", "http://localhost:5173")

DATABASE_PATH = Path(env("DATABASE_PATH", "./data/arena.db"))
UPLOAD_DIR = Path(env("UPLOAD_DIR", "./data/uploads"))
GENERATED_IMAGE_DIR = Path(env("GENERATED_IMAGE_DIR", "./data/generated_images"))

OLLAMA_BASE_URL = env("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL_1 = env("OLLAMA_MODEL_1", "llama3.2:1b")
OLLAMA_MODEL_2 = env("OLLAMA_MODEL_2", "gemma:2b")
OLLAMA_MODEL_3 = env("OLLAMA_MODEL_3", "qwen2.5:0.5b")

GEMINI_API_KEY = env("GEMINI_API_KEY")
GEMINI_MODEL = env("GEMINI_MODEL", "gemini-2.5-flash-lite")

GROQ_API_KEY = env("GROQ_API_KEY")
GROQ_MODEL = env("GROQ_MODEL", "llama-3.1-8b-instant")

OPENROUTER_API_KEY = env("OPENROUTER_API_KEY")
OPENROUTER_MODEL = env("OPENROUTER_MODEL", "openrouter/free")
OPENROUTER_APP_NAME = env("OPENROUTER_APP_NAME", "AI Chatbot Arena Local")

POLLINATIONS_API_KEY = env("POLLINATIONS_API_KEY")

MAX_UPLOAD_MB = int(env("MAX_UPLOAD_MB", "40"))
CHUNK_SIZE = int(env("CHUNK_SIZE", "1200"))
CHUNK_OVERLAP = int(env("CHUNK_OVERLAP", "180"))
MAX_RAG_CHUNKS = int(env("MAX_RAG_CHUNKS", "4"))
MAX_HISTORY_MESSAGES = int(env("MAX_HISTORY_MESSAGES", "8"))
REQUEST_TIMEOUT_SECONDS = float(env("REQUEST_TIMEOUT_SECONDS", "90"))


def ensure_dirs() -> None:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    GENERATED_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
