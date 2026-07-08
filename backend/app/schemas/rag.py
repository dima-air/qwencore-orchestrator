"""
@file: rag.py
@description: Схемы RAG (ChromaDB).
@created: 2026-03-23
"""

from pydantic import BaseModel, Field


class RagDocumentIn(BaseModel):
    id: str = Field(..., max_length=160, description="Логический id документа (чанки получат суффикс __0, __1, …)")
    text: str = Field(..., min_length=1, max_length=500_000)


class RagIngestRequest(BaseModel):
    documents: list[RagDocumentIn] = Field(..., min_length=1, max_length=40)


class RagIngestResponse(BaseModel):
    chunks_added: int
    collection: str


class RagQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    top_k: int = Field(default=6, ge=1, le=24)


class RagQueryHit(BaseModel):
    id: str
    text: str
    distance: float | None = None


class RagQueryResponse(BaseModel):
    hits: list[RagQueryHit]


class RagStatusResponse(BaseModel):
    enabled: bool
    chroma_installed: bool
    persist_dir: str | None = None
    collection: str | None = None
    chunk_count: int | None = None
    detail: str | None = None
    ocr_extra_installed: bool | None = Field(
        default=None,
        description="Установлены pdf2image и pytesseract ([rag-ocr])",
    )
    tesseract_available: bool | None = Field(
        default=None,
        description="Бинарник tesseract доступен в PATH",
    )
    chroma_embedding_model: str | None = Field(
        default=None,
        description="RAG_CHROMA_EMBEDDING_MODEL (пусто = встроенная ONNX Chroma)",
    )
    embedding_extra_ready: bool | None = Field(
        default=None,
        description="Если задана модель ST — импортируется sentence-transformers ([rag-embed])",
    )


class RagIngestPdfResponse(BaseModel):
    chunks_added: int
    collection: str
    document_id: str
    source_filename: str
    pages_read: int
    chars_extracted: int
    extraction_method: str = Field(
        ...,
        description="pypdf — текстовый слой PDF; ocr — Tesseract после пустого слоя",
    )
