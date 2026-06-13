"""Підключення до БД та сесії SQLAlchemy."""
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    """Базовий клас для всіх ORM-моделей."""


def get_db() -> Generator[Session, None, None]:
    """FastAPI-залежність, що віддає сесію БД на час запиту."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Створює всі таблиці (для SQLite/демо; у проді — Alembic-міграції)."""
    from . import models  # noqa: F401  гарантує реєстрацію моделей

    Base.metadata.create_all(bind=engine)
