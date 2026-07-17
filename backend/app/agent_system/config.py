import os
from pydantic import BaseModel, Field
from typing import List, Optional, TypedDict


os.environ["no_proxy"] = "localhost,127.0.0.1,11434"
os.environ["NO_PROXY"] = "localhost,127.0.0.1,11434"

#Состояние графа (State) для LangGraph
class RZDOrchestratorState(TypedDict):
    original_request: str       #Входящий запрос от пользователя ГВЦ РЖД
    task_category: Optional[str] #Категория, которую определит классификатор
    final_response: Optional[str] #Итоговый ответ системы
    errors: List[str]            #Список ошибок, если они возникнут в процессе


#Схема ИИ-Агента для генерации через Qwen
class GeneratedAgentConfig(BaseModel):
    agent_name: str = Field(description="Техническое имя агента на английском (например, LogParserAgent)")
    role: str = Field(description="Роль агента в системе ГВЦ РЖД")
    goal: str = Field(description="Основная цель и задача этого агента")
    backstory: str = Field(description="Контекст и предыстория агента для лучшего исполнения роли")
    allowed_tools: List[str] = Field(default=[], description="Список инструментов, к которым у него есть доступ (например, ['read_logs', 'fetch_api'])")

#Настройки подключения к локальному контуру Qwen (Ollama)
class AgentSystemSettings:
    QWEN_API_BASE: str = "http://127.0.0.1:11434/v1"
    QWEN_MODEL_NAME: str = "qwen2.5:7b"