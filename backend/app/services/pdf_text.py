"""
@file: pdf_text.py
@description: Извлечение текста из PDF для RAG (pypdf; опционально OCR через pdf2image + Tesseract).
@dependencies: pypdf; опционально pdf2image, pytesseract, бинарник tesseract и poppler (система).
@created: 2026-03-23
"""

from __future__ import annotations

from io import BytesIO


def extract_text_from_pdf(
    data: bytes,
    *,
    max_pages: int = 200,
    ocr_fallback: bool = False,
    ocr_dpi: int = 150,
    ocr_lang: str = "rus+eng",
) -> tuple[str, int, str]:
    """
    Возвращает (текст, число обработанных страниц, способ извлечения).

    Способ: ``pypdf`` — слой текста PDF; ``ocr`` — после пустого pypdf при
    ``ocr_fallback=True`` и установленных зависимостях [rag-ocr].

    RuntimeError:
        PYPDF_MISSING — нет пакета pypdf;
        OCR_DEPS_MISSING — запрошен OCR, нет pdf2image/pytesseract;
        OCR_RENDER_FAILED — сбой рендера страниц (часто нет poppler);
        OCR_TESSERACT_FAILED — сбой вызова Tesseract.
    """
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise RuntimeError("PYPDF_MISSING") from e

    reader = PdfReader(BytesIO(data))
    total = len(reader.pages)
    n = min(total, max_pages)
    parts: list[str] = []
    for i in range(n):
        page = reader.pages[i]
        t = page.extract_text()
        if t:
            parts.append(t)
    text = "\n\n".join(parts).strip()
    if text:
        return text, n, "pypdf"
    if not ocr_fallback:
        return "", n, "pypdf"

    try:
        import pytesseract
        from pdf2image import convert_from_bytes
    except ImportError as e:
        raise RuntimeError("OCR_DEPS_MISSING") from e

    dpi = min(max(ocr_dpi, 72), 300)
    try:
        images = convert_from_bytes(
            data,
            dpi=dpi,
            first_page=1,
            last_page=n,
            fmt="png",
        )
    except Exception as e:
        raise RuntimeError(f"OCR_RENDER_FAILED:{e!s}") from e

    ocr_parts: list[str] = []
    try:
        for img in images:
            ocr_parts.append(pytesseract.image_to_string(img, lang=ocr_lang))
    except Exception as e:
        raise RuntimeError(f"OCR_TESSERACT_FAILED:{e!s}") from e

    merged = "\n\n".join(s.strip() for s in ocr_parts if s.strip()).strip()
    return merged, len(images), "ocr"
