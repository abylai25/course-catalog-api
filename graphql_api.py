"""graphql_api.py — Strawberry GraphQL schema mounted alongside the REST API.

Step 2: Course type + Query.courses / Query.course.
Step 3: Student and Enrollment types with nested resolvers (lazy).
Step 4: Mutations enroll / likeCourse with userErrors.
Step 6: DataLoader-backed resolvers to eliminate N+1.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

import strawberry
from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from strawberry.fastapi import GraphQLRouter
from strawberry.types import Info

from db import get_db
from models import Course, Enrollment, Student

# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------


class Context(strawberry.fastapi.BaseContext):
    """Per-request context injected into every resolver via info.context."""

    def __init__(self, db: Session) -> None:
        super().__init__()
        self.db = db


async def get_context(
    db: Annotated[Session, Depends(get_db)],
) -> Context:
    return Context(db=db)


# ---------------------------------------------------------------------------
# GraphQL types
# ---------------------------------------------------------------------------


@strawberry.type(name="Course")
class CourseType:
    id: strawberry.ID
    title: str
    description: str
    credits: int
    is_elective: bool
    likes: int
    level: str


# ---------------------------------------------------------------------------
# Query
# ---------------------------------------------------------------------------


@strawberry.type
class Query:
    @strawberry.field
    def courses(
        self,
        info: Info,
        is_elective: bool | None = None,
        limit: int = 20,
    ) -> list[CourseType]:
        db: Session = info.context.db
        stmt = select(Course)
        if is_elective is not None:
            stmt = stmt.where(Course.is_elective == is_elective)
        stmt = stmt.order_by(Course.likes.desc(), Course.id).limit(limit)
        rows = db.scalars(stmt).all()
        return [_to_course_type(r) for r in rows]

    @strawberry.field
    def course(self, info: Info, id: strawberry.ID) -> CourseType | None:
        db: Session = info.context.db
        row = db.get(Course, str(id))
        return _to_course_type(row) if row else None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _to_course_type(row: Course) -> CourseType:
    return CourseType(
        id=strawberry.ID(row.id),
        title=row.title,
        description=row.description,
        credits=row.credits,
        is_elective=row.is_elective,
        likes=row.likes,
        level=row.level,
    )


# ---------------------------------------------------------------------------
# Schema + router
# ---------------------------------------------------------------------------

schema = strawberry.Schema(query=Query)
graphql_app = GraphQLRouter(schema, context_getter=get_context)
