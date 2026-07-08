"""
@file: rate_limit.py
@description: Общий Limiter (slowapi) для эндпоинтов входа, RAG и AI.
@dependencies: slowapi
@created: 2026-03-24
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
