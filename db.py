from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime

from fastapi import Request
from sqlalchemy import (
    Boolean,
    DateTime,
    Integer,
    MetaData,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import settings

NAMING_CONVENTION = {
    "ix": "%(table_name)s_%(column_0_N_name)s_idx",
    "uq": "%(table_name)s_%(column_0_N_name)s_key",
    "ck": "%(table_name)s_%(constraint_name)s_check",
    "fk": "%(table_name)s_%(column_0_name)s_fkey",
    "pk": "%(table_name)s_pkey",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {
        str: Text(),
        int: Integer(),
        bool: Boolean(),
        datetime: DateTime(timezone=True),
    }


engine = create_engine(settings.database_url, echo=settings.sql_echo)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db(request: Request) -> Iterator[Session]:
    """Yield a SQLAlchemy Session instrumented with the SQL query counter.

    ``request`` is a FastAPI special parameter injected automatically (does not
    appear as a query param).  We read ``request.state._sql_box`` planted by
    the counter middleware and pass it to ``counter.attach`` so the
    engine-level ``before_cursor_execute`` listener can increment it.
    """
    import counter  # local import avoids a circular dep at module load time

    box: list[int] = getattr(request.state, "_sql_box", [0])

    with SessionLocal() as session:
        counter.attach(session, box)
        yield session
