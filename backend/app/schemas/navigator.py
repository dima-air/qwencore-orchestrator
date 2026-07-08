"""
@file: navigator.py
@description: Схемы ответа API Navigator (справочник без LLM).
@created: 2026-03-23
"""

from typing import Any

from pydantic import BaseModel, Field


class NavigatorScenarioEndpoint(BaseModel):
    method: str
    path: str
    note: str | None = None


class NavigatorScenarioItem(BaseModel):
    slug: str
    title: str
    description: str
    endpoints: list[NavigatorScenarioEndpoint]


class NavigatorMirapolisModule(BaseModel):
    name: str
    hint: str


class NavigatorMirapolisBlock(BaseModel):
    version: str = Field(description="Версия инструкции REST API")
    base_path_pattern: str
    signing: str
    modules: list[NavigatorMirapolisModule]


class NavigatorCoreEndpoint(BaseModel):
    method: str
    path: str
    summary: str


class NavigatorCatalog(BaseModel):
    """Статический справочник для операторов и будущего RAG."""

    smartlms_version: str
    mirapolis: NavigatorMirapolisBlock
    scenarios: list[NavigatorScenarioItem]
    smartlms_api: list[NavigatorCoreEndpoint]
    hints: list[str]
    doc_links: dict[str, str]


class NavigatorSearchResult(BaseModel):
    """Простой поиск по каталогу (без эмбеддингов)."""

    query: str
    matches: list[dict[str, Any]]
