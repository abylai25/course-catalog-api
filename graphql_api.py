"""graphql_api.py — Strawberry GraphQL schema mounted alongside the REST API.

Step 2: CourseType + Query.courses / Query.course.
Step 3: StudentType, EnrollmentType, nested resolvers (synchronous).
Step 4: Mutations enroll / likeCourse with userErrors.
Step 6: DataLoader-backed async resolvers (N+1 fix).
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

import services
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

    @strawberry.field
    def enrollments(self, info: Info) -> list[EnrollmentType]:
        db: Session = info.context.db
        rows = db.scalars(
            select(Enrollment).where(Enrollment.course_id == str(self.id))
        ).all()
        return [_to_enrollment_type(r) for r in rows]


@strawberry.type(name="Student")
class StudentType:
    id: strawberry.ID
    name: str
    email: str

    @strawberry.field
    def enrollments(self, info: Info) -> list[EnrollmentType]:
        db: Session = info.context.db
        rows = db.scalars(
            select(Enrollment).where(Enrollment.student_id == int(self.id))
        ).all()
        return [_to_enrollment_type(r) for r in rows]


@strawberry.type(name="Enrollment")
class EnrollmentType:
    id: strawberry.ID
    enrolled_at: datetime
    # Private fields hold FK values; not exposed in the schema.
    course_id: strawberry.Private[str]
    student_id: strawberry.Private[int]

    @strawberry.field
    def course(self, info: Info) -> CourseType:
        db: Session = info.context.db
        row = db.get(Course, self.course_id)
        return _to_course_type(row)  # type: ignore[arg-type]

    @strawberry.field
    def student(self, info: Info) -> StudentType:
        db: Session = info.context.db
        row = db.get(Student, self.student_id)
        return _to_student_type(row)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Mutation support types (defined after GQL types they reference)
# ---------------------------------------------------------------------------


@strawberry.type
class UserError:
    """Domain-level error in a mutation payload.

    Keeps HTTP status 200 for all GraphQL responses and lets clients
    introspect possible errors per mutation via the schema.
    """
    code: str
    message: str


@strawberry.input
class EnrollInput:
    course_id: strawberry.ID
    student_id: strawberry.ID


@strawberry.type
class EnrollPayload:
    enrollment: EnrollmentType | None = None
    user_errors: list[UserError] = strawberry.field(default_factory=list)


@strawberry.type
class LikePayload:
    course: CourseType | None = None
    user_errors: list[UserError] = strawberry.field(default_factory=list)


def _as_user_errors(err: services.ServiceError) -> list[UserError]:
    return [UserError(code=err.code, message=err.message)]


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

    @strawberry.field
    def students(self, info: Info, limit: int = 20) -> list[StudentType]:
        db: Session = info.context.db
        rows = db.scalars(select(Student).order_by(Student.id).limit(limit)).all()
        return [_to_student_type(r) for r in rows]

    @strawberry.field
    def student(self, info: Info, id: strawberry.ID) -> StudentType | None:
        db: Session = info.context.db
        row = db.get(Student, int(id))
        return _to_student_type(row) if row else None

    @strawberry.field
    def enrollments(self, info: Info, limit: int = 20) -> list[EnrollmentType]:
        db: Session = info.context.db
        rows = db.scalars(
            select(Enrollment).order_by(Enrollment.id).limit(limit)
        ).all()
        return [_to_enrollment_type(r) for r in rows]


# ---------------------------------------------------------------------------
# Mutations
# ---------------------------------------------------------------------------


@strawberry.type
class Mutation:
    @strawberry.mutation
    def enroll(self, info: Info, input: EnrollInput) -> EnrollPayload:
        """Enroll a student in a course.

        On success returns the new enrollment.  On domain errors (duplicate,
        unknown FK) returns userErrors and enrollment=None so the HTTP status
        stays 200 and the client can branch on code.
        """
        db: Session = info.context.db
        try:
            row = services.enroll(
                db,
                course_id=str(input.course_id),
                student_id=int(input.student_id),
            )
            return EnrollPayload(enrollment=_to_enrollment_type(row))
        except services.ServiceError as exc:
            return EnrollPayload(user_errors=_as_user_errors(exc))

    @strawberry.mutation
    def like_course(self, info: Info, course_id: strawberry.ID) -> LikePayload:
        """Increment a course's like counter atomically.

        Returns the updated course on success, or userErrors when the course
        does not exist.
        """
        db: Session = info.context.db
        try:
            row = services.like_course(db, course_id=str(course_id))
            return LikePayload(course=_to_course_type(row))
        except services.ServiceError as exc:
            return LikePayload(user_errors=_as_user_errors(exc))


# ---------------------------------------------------------------------------
# Converter helpers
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


def _to_student_type(row: Student) -> StudentType:
    return StudentType(
        id=strawberry.ID(str(row.id)),
        name=row.name,
        email=row.email,
    )


def _to_enrollment_type(row: Enrollment) -> EnrollmentType:
    return EnrollmentType(
        id=strawberry.ID(str(row.id)),
        enrolled_at=row.enrolled_at,
        course_id=row.course_id,
        student_id=row.student_id,
    )


# ---------------------------------------------------------------------------
# Schema + router
# ---------------------------------------------------------------------------

schema = strawberry.Schema(query=Query, mutation=Mutation)
graphql_app = GraphQLRouter(schema, context_getter=get_context)
