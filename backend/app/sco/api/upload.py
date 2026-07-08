"""
@file: upload.py
@description: Роутер загрузки Excel файлов
@dependencies: FastAPI, UploadFile
@created: 2025-03-17
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile

from app.core.config import get_settings
from app.sco.utils.excel_parser import detect_file_type

router = APIRouter()

_BACKEND_DIR = Path(__file__).resolve().parents[3]


def _doc_in_dir() -> Path:
    p = Path(get_settings().sco_data_dir)
    if not p.is_absolute():
        p = (_BACKEND_DIR / p).resolve()
    return p
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB


@router.post("/upload")
async def upload_file(file: UploadFile):
    """Загрузка Excel файла в папку Doc/In/."""
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Только Excel файлы (.xlsx, .xls)")

    safe_filename = Path(file.filename).name
    if not safe_filename or safe_filename.startswith("."):
        raise HTTPException(status_code=400, detail="Недопустимое имя файла")

    doc_in = _doc_in_dir()
    doc_in.mkdir(parents=True, exist_ok=True)
    target = doc_in / safe_filename

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail=f"Файл превышает {MAX_FILE_SIZE // (1024*1024)} МБ")

    target.write_bytes(content)

    ftype = detect_file_type(safe_filename)
    return {"filename": safe_filename, "type": ftype, "status": "uploaded"}
