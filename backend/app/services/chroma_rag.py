"""
@file: chroma_rag.py
@description: ChromaDB: чанкинг, индексация, запрос (опциональная зависимость chromadb).
@created: 2026-03-23
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

COLLECTION_NAME = "smartlms_rag"


def embedding_function_for_rag(model_name: str) -> Any | None:
    """SentenceTransformers для Chroma; пустая строка — встроенная ONNX-модель Chroma."""
    key = model_name.strip()
    if not key:
        return None
    try:
        from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    except ImportError as e:
        raise RuntimeError("RAG_EMBED_DEPS_MISSING") from e
    try:
        return SentenceTransformerEmbeddingFunction(model_name=key)
    except Exception as e:
        raise RuntimeError("RAG_EMBED_DEPS_MISSING") from e


def chunk_text(text: str, max_chars: int = 1200, overlap: int = 120) -> list[str]:
    t = text.strip()
    if not t:
        return []
    if len(t) <= max_chars:
        return [t]
    out: list[str] = []
    i = 0
    step = max(1, max_chars - overlap)
    while i < len(t):
        out.append(t[i : i + max_chars])
        i += step
    return out


def _chromadb_module():
    try:
        import chromadb
    except ImportError as e:
        raise RuntimeError("CHROMADB_MISSING") from e
    return chromadb


def _client(persist_dir: str):
    chromadb = _chromadb_module()
    root = Path(persist_dir)
    root.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(root))


def get_collection(persist_dir: str, *, embedding_model: str = "") -> Any:
    client = _client(persist_dir)
    ef = embedding_function_for_rag(embedding_model)
    meta = {"description": "SmartLMS RAG (Mirapolis docs, внутренние заметки)"}
    if ef is None:
        return client.get_or_create_collection(COLLECTION_NAME, metadata=meta)
    return client.get_or_create_collection(
        COLLECTION_NAME,
        metadata=meta,
        embedding_function=ef,
    )


def ingest_documents(
    persist_dir: str,
    items: list[tuple[str, str]],
    *,
    embedding_model: str = "",
) -> int:
    ids: list[str] = []
    docs: list[str] = []
    for doc_id, text in items:
        for i, chunk in enumerate(chunk_text(text)):
            ids.append(f"{doc_id}__{i}")
            docs.append(chunk)
    if not docs:
        return 0
    col = get_collection(persist_dir)
    col.add(ids=ids, documents=docs, upsert=True)
    return len(docs)


def query_collection(persist_dir: str, query: str, top_k: int) -> list[dict[str, Any]]:
    col = get_collection(persist_dir)
    n = col.count()
    if n == 0:
        return []
    res = col.query(query_texts=[query], n_results=min(top_k, max(n, 1)))
    ids_batch = res.get("ids") or []
    docs_batch = res.get("documents") or []
    dist_batch = res.get("distances") or []
    if not ids_batch or not docs_batch:
        return []
    ids = ids_batch[0]
    documents = docs_batch[0]
    distances = dist_batch[0] if dist_batch else [None] * len(ids)
    hits = []
    for i, doc_id in enumerate(ids):
        text = documents[i] if i < len(documents) else ""
        d = distances[i] if i < len(distances) else None
        dist_f = float(d) if isinstance(d, (int, float)) else None
        hits.append({"id": doc_id, "text": text, "distance": dist_f})
    return hits


def collection_chunk_count(persist_dir: str, *, embedding_model: str = "") -> int:
    col = get_collection(persist_dir, embedding_model=embedding_model)
    return int(col.count())
