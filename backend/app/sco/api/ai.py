"""
@file: ai.py
@description: Роутер ИИ-помощника (DeepSeek API)
@dependencies: FastAPI, services.llm_service
@created: 2025-03-17
"""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.sco.services.llm_service import chat_with_llm, generate_weekly_summary

router = APIRouter()

MAX_MESSAGE_LENGTH = 4000


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=MAX_MESSAGE_LENGTH)


class ChatResponse(BaseModel):
    reply: str


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Отправка сообщения в LLM и получение ответа."""
    reply = await chat_with_llm(request.message)
    return ChatResponse(reply=reply)


@router.get("/summary")
async def get_weekly_summary(period: str | None = None):
    """Автогенерируемая сводка за выбранный период (week:id | month:YYYY-MM | quarter:YYYY-Qn)."""
    summary = await generate_weekly_summary(period=period)
    return {"summary": summary}
