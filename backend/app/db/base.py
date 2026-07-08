"""
@file: base.py
@description: Declarative base для SQLAlchemy.
@dependencies: sqlalchemy
@created: 2026-03-23
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
