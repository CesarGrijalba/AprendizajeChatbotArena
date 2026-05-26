from __future__ import annotations

import random
import time
import uuid
from urllib.parse import quote_plus

import httpx

from .. import config


def _clean_prompt(prompt: str) -> str:
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        clean_prompt = "educational illustration"
    return clean_prompt[:350]


def _image_suffix(content_type: str) -> str:
    content_type = content_type.split(";")[0].strip().lower()

    if content_type == "image/png":
        return ".png"

    if content_type in {"image/jpeg", "image/jpg"}:
        return ".jpg"

    if content_type == "image/webp":
        return ".webp"

    return ".jpg"


def pollinations_image_url(
    prompt: str,
    width: int = 1024,
    height: int = 1024,
    seed: int | None = None,
    cache_buster: int | None = None,
) -> str:
    clean_prompt = _clean_prompt(prompt)
    encoded = quote_plus(clean_prompt)
    seed = seed or random.randint(1, 999_999_999)
    cache_buster = cache_buster or int(time.time() * 1000)

    url = (
        f"https://image.pollinations.ai/prompt/{encoded}"
        f"?width={width}"
        f"&height={height}"
        f"&seed={seed}"
        f"&nologo=true"
        f"&enhance=true"
        f"&safe=true"
        f"&cacheBust={cache_buster}"
    )

    if config.POLLINATIONS_API_KEY:
        url += f"&key={quote_plus(config.POLLINATIONS_API_KEY)}"

    return url


async def generate_and_save_pollinations_image(
    prompt: str,
    width: int = 1024,
    height: int = 1024,
) -> dict:
    """
    Genera una imagen, espera a que llegue completa, la guarda localmente
    y devuelve una ruta local. Esto evita imágenes rotas en el frontend.
    """

    clean_prompt = _clean_prompt(prompt)
    seed = random.randint(1, 999_999_999)
    cache_buster = int(time.time() * 1000)

    external_url = pollinations_image_url(
        prompt=clean_prompt,
        width=width,
        height=height,
        seed=seed,
        cache_buster=cache_buster,
    )

    started = time.perf_counter()

    timeout_seconds = max(float(config.REQUEST_TIMEOUT_SECONDS), 120.0)

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=30.0),
            follow_redirects=True,
        ) as client:
            response = await client.get(external_url)
    except httpx.HTTPError as exc:
        raise RuntimeError(f"No se pudo contactar el generador de imágenes: {exc}") from exc

    elapsed_ms = int((time.perf_counter() - started) * 1000)

    if response.status_code != 200:
        raise RuntimeError(f"El generador respondió con estado {response.status_code}")

    content_type = response.headers.get("content-type", "image/jpeg")

    if not content_type.startswith("image/"):
        raise RuntimeError("El generador no devolvió una imagen válida")

    config.GENERATED_IMAGE_DIR.mkdir(parents=True, exist_ok=True)

    suffix = _image_suffix(content_type)
    filename = f"{int(time.time())}_{uuid.uuid4().hex}{suffix}"
    file_path = config.GENERATED_IMAGE_DIR / filename

    file_path.write_bytes(response.content)

    return {
        "provider": "pollinations-local-cache",
        "prompt_received": clean_prompt,
        "filename": filename,
        "image_url": f"/api/image/file/{filename}",
        "width": width,
        "height": height,
        "seed": seed,
        "elapsed_ms": elapsed_ms,
        "content_type": content_type,
    }