from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from pypdf import PdfReader
from docx import Document as DocxDocument
from openpyxl import load_workbook
from pptx import Presentation

TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".html", ".htm", ".xml", ".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".sql", ".yml", ".yaml"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


def normalize_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text(path: Path) -> tuple[str, str]:
    """Return (text, notes). Notes explains limitations for unsupported/scanned files."""
    suffix = path.suffix.lower()

    if suffix in TEXT_EXTENSIONS:
        return normalize_text(path.read_text(encoding="utf-8", errors="ignore")), ""

    if suffix == ".pdf":
        reader = PdfReader(str(path))
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                pages.append(f"\n\n[Página {i}]\n{page_text}")
        text = normalize_text("\n".join(pages))
        notes = ""
        if not text:
            notes = "PDF detectado, pero no se pudo extraer texto. Puede ser un escaneo; requiere OCR externo."
        return text, notes

    if suffix == ".docx":
        doc = DocxDocument(str(path))
        parts: list[str] = []
        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                parts.append(paragraph.text)
        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                if any(cells):
                    parts.append(" | ".join(cells))
        return normalize_text("\n".join(parts)), ""

    if suffix in {".xlsx", ".xlsm"}:
        wb = load_workbook(filename=str(path), read_only=True, data_only=True)
        parts: list[str] = []
        for ws in wb.worksheets:
            parts.append(f"\n[Hoja: {ws.title}]")
            for row in ws.iter_rows(values_only=True):
                cells = [str(cell) for cell in row if cell is not None]
                if cells:
                    parts.append(" | ".join(cells))
        return normalize_text("\n".join(parts)), ""

    if suffix == ".pptx":
        prs = Presentation(str(path))
        parts: list[str] = []
        for idx, slide in enumerate(prs.slides, start=1):
            parts.append(f"\n[Diapositiva {idx}]")
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    parts.append(shape.text.strip())
        return normalize_text("\n".join(parts)), ""

    if suffix in IMAGE_EXTENSIONS:
        # OCR is intentionally optional: it needs a system-level Tesseract install.
        try:
            import pytesseract  # type: ignore
            from PIL import Image

            text = pytesseract.image_to_string(Image.open(path), lang="spa+eng")
            return normalize_text(text), "Texto extraído con OCR opcional. Si sale vacío, revisa instalación de Tesseract."
        except Exception:
            return "", "Imagen detectada. Para aprender texto dentro de imágenes escaneadas instala OCR/Tesseract o convierte la imagen a PDF con texto."

    return "", f"Formato {suffix or 'sin extensión'} detectado, pero aún no tiene extractor de texto configurado."


def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 180) -> list[str]:
    text = normalize_text(text)
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(text):
            break
        start = max(0, end - overlap)
    return chunks
