from __future__ import annotations

from pydantic import BaseModel, Field
from typing import Literal


class RepositoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)


class ChatRequest(BaseModel):
    model_key: str
    message: str = Field(min_length=1)
    conversation_id: int | None = None
    repository_id: int | None = None
    mode: Literal["normal", "rag"] = "normal"


class CompareRequest(BaseModel):
    model_keys: list[str] = Field(min_length=2)
    prompt: str = Field(min_length=1)
    mode: Literal["general", "rag"] = "general"
    repository_id: int | None = None
    evaluation_mode: Literal["scored", "direct"] = "scored"


class ImageRequest(BaseModel):
    prompt: str = Field(min_length=3)
    width: int = Field(default=1024, ge=256, le=1536)
    height: int = Field(default=1024, ge=256, le=1536)
