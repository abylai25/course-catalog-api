"""counter.py — per-request SQL query counter.

Design
------
We listen for ``before_cursor_execute`` on the *engine*.  The handler reads
``conn.info.get("_sql_box")`` — a ``list[int]`` that the route's ``get_db``
dependency stored there before yielding the session.

``connection.info`` is a plain dict that travels with the connection object for
its lifetime and is accessible from every event handler that receives that
connection, regardless of thread.  This is the official SQLAlchemy pattern for
storing per-connection state without threading concerns.

``get_db`` uses ``session.get_bind()`` after the session is started to obtain
the underlying ``Connection``, then stores the box in its ``.info`` dict.
Because the session binds lazily, we hook into ``SessionEvents.after_begin``
which fires as soon as the first transaction is opened.
"""

from __future__ import annotations

from fastapi import FastAPI, Request, Response
from sqlalchemy import event
from sqlalchemy.orm import Session

from db import engine

_BOX_KEY = "_sql_box"


@event.listens_for(engine, "before_cursor_execute")
def _count(conn, cursor, statement, parameters, context, executemany):
    box: list[int] | None = conn.info.get(_BOX_KEY)
    if box is not None:
        box[0] += 1


def attach(session: Session, box: list[int]) -> None:
    """Plant *box* into the session's connection info on first transaction.

    Uses ``after_begin`` which fires once per transaction with the live
    ``Connection`` object.
    """
    @event.listens_for(session, "after_begin")
    def _after_begin(sess, transaction, connection):
        connection.info[_BOX_KEY] = box


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def _sql_counter_middleware(request: Request, call_next) -> Response:
        box: list[int] = [0]
        setattr(request.state, _BOX_KEY, box)

        response: Response = await call_next(request)

        response.headers["X-SQL-Queries"] = str(box[0])
        return response
