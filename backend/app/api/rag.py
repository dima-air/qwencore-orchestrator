"""
@file: rag.py
@description: RAG API (ChromaDB). Требует optional-dependencies [rag] и RAG_ENABLED=true.
@created: 2026-03-23
"""

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status

from app.api.deps import require_admin
from app.core.config import get_settings
from app.models.user import User
from app.rate_limit import limiter
from app.schemas.rag import (
    RagIngestPdfResponse,
    RagIngestRequest,
    RagIngestResponse,
    RagQueryHit,
    RagQueryRequest,
    RagQueryResponse,
    RagStatusResponse,
)
from app.services.pdf_text import extract_text_from_pdf

router = APIRouter(prefix="/rag", tags=["rag"])


def _embedding_status_fields() -> tuple[str | None, bool | None]:
    settings = get_settings()
    m = settings.rag_chroma_embedding_model.strip()
    if not m:
        return None, None
    try:
        import sentence_transformers  # noqa: F401
    except ImportError:
        return m, False
    return m, True


def _ocr_probe() -> tuple[bool, bool]:
    """(pdf2image+pytesseract импортируются, tesseract отвечает)."""
    try:
        import pdf2image  # noqa: F401
        import pytesseract
    except ImportError:
        return False, False
    try:
        pytesseract.get_tesseract_version()
        return True, True
    except Exception:
        return True, False


def _require_rag_enabled() -> None:
    if not get_settings().rag_enabled:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="RAG отключён: задайте RAG_ENABLED=true в окружении",
        )


def _run_chroma(fn):
    _require_rag_enabled()
    try:
        return fn()
    except RuntimeError as e:
        if str(e) == "CHROMADB_MISSING":
            raise HTTPException(
                status.HTTP_501_NOT_IMPLEMENTED,
                detail="Пакет chromadb не установлен: pip install 'smartlms-backend[rag]'",
            ) from e
        if str(e) == "RAG_EMBED_DEPS_MISSING":
            raise HTTPException(
                status.HTTP_501_NOT_IMPLEMENTED,
                detail=(
                    "Эмбеддинги SentenceTransformers: pip install 'smartlms-backend[rag-embed]' "
                    "(или смените RAG_CHROMA_EMBEDDING_MODEL)"
                ),
            ) from e
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) from e


@router.get("/status", response_model=RagStatusResponse)
def rag_status(_: User = Depends(require_admin)) -> RagStatusResponse:
    settings = get_settings()
    ocr_installed, tess_ok = (False, False)
    if settings.rag_enabled:
        ocr_installed, tess_ok = _ocr_probe()
    emb_m, emb_ok = _embedding_status_fields()
    if not settings.rag_enabled:
        return RagStatusResponse(
            enabled=False,
            chroma_installed=False,
            detail="RAG_ENABLED=false",
            ocr_extra_installed=ocr_installed or None,
            tesseract_available=tess_ok or None,
            chroma_embedding_model=emb_m,
            embedding_extra_ready=emb_ok,
        )
    try:
        import chromadb  # noqa: F401
    except ImportError:
        return RagStatusResponse(
            enabled=True,
            chroma_installed=False,
            persist_dir=settings.chroma_persist_dir,
            detail="chromadb не установлен (optional-dependencies [rag])",
            ocr_extra_installed=ocr_installed,
            tesseract_available=tess_ok,
            chroma_embedding_model=emb_m,
            embedding_extra_ready=emb_ok,
        )
    try:
        from app.services.chroma_rag import COLLECTION_NAME, collection_chunk_count

        em = settings.rag_chroma_embedding_model.strip()
        n = collection_chunk_count(settings.chroma_persist_dir, embedding_model=em)
        return RagStatusResponse(
            enabled=True,
            chroma_installed=True,
            persist_dir=settings.chroma_persist_dir,
            collection=COLLECTION_NAME,
            chunk_count=n,
            ocr_extra_installed=ocr_installed,
            tesseract_available=tess_ok,
            chroma_embedding_model=emb_m,
            embedding_extra_ready=emb_ok,
        )
    except Exception as e:
        if isinstance(e, RuntimeError) and str(e) == "RAG_EMBED_DEPS_MISSING":
            return RagStatusResponse(
                enabled=True,
                chroma_installed=True,
                persist_dir=settings.chroma_persist_dir,
                detail=(
                    "Задан RAG_CHROMA_EMBEDDING_MODEL, но не установлен [rag-embed] "
                    "(sentence-transformers) или модель недоступна"
                ),
                ocr_extra_installed=ocr_installed,
                tesseract_available=tess_ok,
                chroma_embedding_model=emb_m,
                embedding_extra_ready=False,
            )
        return RagStatusResponse(
            enabled=True,
            chroma_installed=True,
            persist_dir=settings.chroma_persist_dir,
            detail=str(e)[:500],
            ocr_extra_installed=ocr_installed,
            tesseract_available=tess_ok,
            chroma_embedding_model=emb_m,
            embedding_extra_ready=emb_ok,
        )


@router.post("/ingest", response_model=RagIngestResponse)
@limiter.limit("30/minute")
def rag_ingest(
    request: Request,
    body: RagIngestRequest,
    _: User = Depends(require_admin),
) -> RagIngestResponse:
    settings = get_settings()

    def _ingest():
        from app.services.chroma_rag import COLLECTION_NAME, ingest_documents

        pairs = [(d.id, d.text) for d in body.documents]
        em = settings.rag_chroma_embedding_model.strip()
        n = ingest_documents(settings.chroma_persist_dir, pairs, embedding_model=em)
        return RagIngestResponse(chunks_added=n, collection=COLLECTION_NAME)

    return _run_chroma(_ingest)


@router.post("/ingest-pdf", response_model=RagIngestPdfResponse)
async def rag_ingest_pdf(
    _: User = Depends(require_admin),
    file: UploadFile = File(...),
    document_id: str | None = Form(None),
) -> RagIngestPdfResponse:
    settings = get_settings()
    body = await file.read()
    if len(body) > settings.max_upload_bytes:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Файл слишком большой",
        )
    fn = file.filename or "document.pdf"
    if not fn.lower().endswith(".pdf"):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Нужен файл с расширением .pdf",
        )
    stem = Path(fn).stem[:120] or "pdf"
    doc_id = (document_id or stem).strip() or "pdf-doc"
    if any(c in doc_id for c in ("/", "\\")) or ".." in doc_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Недопустимый document_id",
        )

    try:
        text, pages_read, extraction_method = extract_text_from_pdf(
            body,
            max_pages=settings.rag_pdf_max_pages,
            ocr_fallback=settings.rag_pdf_ocr_fallback,
            ocr_dpi=settings.rag_pdf_ocr_dpi,
            ocr_lang=settings.rag_pdf_ocr_lang,
        )
    except RuntimeError as e:
        msg = str(e)
        if msg == "PYPDF_MISSING":
            raise HTTPException(
                status.HTTP_501_NOT_IMPLEMENTED,
                detail="Пакет pypdf не установлен (extra [rag])",
            ) from e
        if msg == "OCR_DEPS_MISSING":
            raise HTTPException(
                status.HTTP_501_NOT_IMPLEMENTED,
                detail="OCR: установите pip 'smartlms-backend[rag-ocr]' и Tesseract + poppler (см. README)",
            ) from e
        if msg.startswith("OCR_RENDER_FAILED:"):
            raise HTTPException(
                status.HTTP_501_NOT_IMPLEMENTED,
                detail="OCR: не удалось преобразовать PDF в изображения (часто не установлен poppler-utils)",
            ) from e
        if msg.startswith("OCR_TESSERACT_FAILED:"):
            raise HTTPException(
                status.HTTP_501_NOT_IMPLEMENTED,
                detail="OCR: ошибка Tesseract — проверьте PATH и языковые пакеты",
            ) from e
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=msg) from e
    if not text:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Из PDF не извлечён текст. Для сканов включите RAG_PDF_OCR_FALLBACK=true и поставьте [rag-ocr] + Tesseract",
        )

    def _ingest():
        from app.services.chroma_rag import COLLECTION_NAME, ingest_documents

        em = settings.rag_chroma_embedding_model.strip()
        n = ingest_documents(settings.chroma_persist_dir, [(doc_id, text)], embedding_model=em)
        return RagIngestPdfResponse(
            chunks_added=n,
            collection=COLLECTION_NAME,
            document_id=doc_id,
            source_filename=fn[:512],
            pages_read=pages_read,
            chars_extracted=len(text),
            extraction_method=extraction_method,
        )

    return _run_chroma(_ingest)


@router.post("/query", response_model=RagQueryResponse)
@limiter.limit("30/minute")
def rag_query(
    request: Request,
    body: RagQueryRequest,
    _: User = Depends(require_admin),
) -> RagQueryResponse:
    settings = get_settings()

    def _q():
        from app.services.chroma_rag import query_collection

        em = settings.rag_chroma_embedding_model.strip()
        raw = query_collection(
            settings.chroma_persist_dir,
            body.query.strip(),
            body.top_k,
            embedding_model=em,
        )
        hits = [RagQueryHit(**h) for h in raw]
        return RagQueryResponse(hits=hits)

    return _run_chroma(_q)
