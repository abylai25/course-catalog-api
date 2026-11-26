"""graphql_api.py — Strawberry GraphQL schema alongside the REST API.

Steps 2-4: Course, Student, Enrollment types; queries; mutations.
Step 6:    DataLoader-backed async resolvers eliminating N+1.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

import strawberry
from fastapi import Depends
from graphql import GraphQLError
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import InstrumentedAttribute
from strawberry.dataloader import DataLoader
from strawberry.extensions.disable_introspection import DisableIntrospection
from strawberry.extensions.mask_errors import MaskErrors
from strawberry.extensions.max_aliases import MaxAliasesLimiter
from strawberry.extensions.query_depth_limiter import QueryDepthLimiter
from strawberry.fastapi import GraphQLRouter
from strawberry.types import Info

import services
from config import settings
from db import get_db
from models import Course, Enrollment, Student
from models import User
from auth import get_optional_user, can_access_student

# ---------------------------------------------------------------------------
# DataLoader factory
# ---------------------------------------------------------------------------


def batch_loader(
    db: Session,
    column: InstrumentedAttribute,
    many: bool = False,
) -> DataLoader:
    """Return a DataLoader that batch-fetches rows for the mapped column.

    ``many=False`` — one row per key (Course, Student).
    ``many=True``  — list of rows per key (enrollments of a course/student).

    The mapper and Python attribute name are derived from the column, and
    results are returned in the same order as *keys*.
    """
    async def load_fn(keys: list) -> list:
        model = column.class_
        rows = db.scalars(select(model).where(column.in_(keys))).all()

        attr = column.key
        grouped: dict = {k: [] for k in keys}
        for row in rows:
            grouped[getattr(row, attr)].append(row)

        if many:
            return [grouped[k] for k in keys]
        else:
            # Return the first (and only) row or None for missing keys.
            return [grouped[k][0] if grouped[k] else None for k in keys]

    return DataLoader(load_fn=load_fn)


def check_limit(limit: int) -> int:
    if not 1 <= limit <= 100:
        raise GraphQLError("limit must be between 1 and 100")
    return limit


def parse_id(value: str | strawberry.ID) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise GraphQLError(f"Invalid ID: {value!r}") from exc


def should_mask(error: GraphQLError) -> bool:
    return error.original_error is not None and not isinstance(
        error.original_error, GraphQLError
    )


# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------


class Context(strawberry.fastapi.BaseContext):
    """Per-request GraphQL context with one DB session and four DataLoaders."""

    def __init__(self, db: Session, user: User | None = None) -> None:
        super().__init__()
        self.db = db
        self.user = user
        # one-row loaders (PK lookup)
        self.course_loader: DataLoader = batch_loader(db, Course.id)
        self.student_loader: DataLoader = batch_loader(db, Student.id)
        # many-row loaders (FK list)
        self.enrollments_of_course: DataLoader = batch_loader(
            db, Enrollment.course_id, many=True
        )
        self.enrollments_of_student: DataLoader = batch_loader(
            db, Enrollment.student_id, many=True
        )


async def get_context(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User | None, Depends(get_optional_user)],
) -> Context:
    return Context(db=db, user=user)


# ---------------------------------------------------------------------------
# GraphQL types
# ---------------------------------------------------------------------------


class IsAuthenticated(strawberry.BasePermission):
    message = "Authentication required"

    def has_permission(self, source, info: Info, **kwargs) -> bool:
        return info.context.user is not None


class IsAdmin(strawberry.BasePermission):
    message = "Admin role required"

    def has_permission(self, source, info: Info, **kwargs) -> bool:
        user = info.context.user
        return user is not None and user.role == "admin"


class IsSelfOrAdmin(strawberry.BasePermission):
    message = "You can view only your own student record"

    def has_permission(self, source, info: Info, **kwargs) -> bool:
        user = info.context.user
        return user is not None and can_access_student(user, int(source.id))


@strawberry.type(name="User")
class UserType:
    id: strawberry.ID
    email: str
    role: str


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
    async def enrollments(self, info: Info) -> list[EnrollmentType]:
        rows: list[Enrollment] = await info.context.enrollments_of_course.load(
            str(self.id)
        )
        return [_to_enrollment_type(r) for r in rows]


@strawberry.type(name="Student")
class StudentType:
    id: strawberry.ID
    name: str
    email: str | None = strawberry.field(permission_classes=[IsSelfOrAdmin])

    @strawberry.field
    async def enrollments(self, info: Info) -> list[EnrollmentType]:
        rows: list[Enrollment] = await info.context.enrollments_of_student.load(
            int(self.id)
        )
        return [_to_enrollment_type(r) for r in rows]


@strawberry.type(name="Enrollment")
class EnrollmentType:
    id: strawberry.ID
    enrolled_at: datetime
    # Private FK values — not exposed in the schema.
    course_id: strawberry.Private[str]
    student_id: strawberry.Private[int]

    @strawberry.field
    async def course(self, info: Info) -> CourseType:
        row: Course = await info.context.course_loader.load(self.course_id)
        return _to_course_type(row)

    @strawberry.field
    async def student(self, info: Info) -> StudentType:
        row: Student = await info.context.student_loader.load(self.student_id)
        return _to_student_type(row)


# ---------------------------------------------------------------------------
# Mutation support types
# ---------------------------------------------------------------------------


@strawberry.type
class UserError:
    """Domain-level error returned inside a mutation payload.

    Using userErrors keeps every GraphQL HTTP response at 200 and lets clients
    introspect possible errors per mutation from the schema.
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
    @strawberry.field(permission_classes=[IsAuthenticated])
    def me(self, info: Info) -> UserType:
        user: User = info.context.user
        return UserType(
            id=strawberry.ID(str(user.id)),
            email=user.email,
            role=user.role,
        )

    @strawberry.field
    def courses(
        self,
        info: Info,
        is_elective: bool | None = None,
        limit: int = 20,
    ) -> list[CourseType]:
        check_limit(limit)
        db: Session = info.context.db
        stmt = select(Course)
        if is_elective is not None:
            stmt = stmt.where(Course.is_elective == is_elective)
        stmt = stmt.order_by(Course.likes.desc(), Course.id).limit(limit)
        return [_to_course_type(r) for r in db.scalars(stmt).all()]

    @strawberry.field
    def course(self, info: Info, id: strawberry.ID) -> CourseType | None:
        row = info.context.db.get(Course, str(id))
        return _to_course_type(row) if row else None

    @strawberry.field(permission_classes=[IsAdmin])
    def students(self, info: Info, limit: int = 20) -> list[StudentType]:
        check_limit(limit)
        db: Session = info.context.db
        rows = db.scalars(select(Student).order_by(Student.id).limit(limit)).all()
        return [_to_student_type(r) for r in rows]

    @strawberry.field
    def student(self, info: Info, id: strawberry.ID) -> StudentType | None:
        row = info.context.db.get(Student, parse_id(id))
        return _to_student_type(row) if row else None

    @strawberry.field
    def enrollments(self, info: Info, limit: int = 20) -> list[EnrollmentType]:
        check_limit(limit)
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
        """Enroll a student in a course; returns userErrors on domain failures."""
        db: Session = info.context.db
        try:
            row = services.enroll(
                db,
                course_id=str(input.course_id),
                student_id=parse_id(input.student_id),
            )
            return EnrollPayload(enrollment=_to_enrollment_type(row))
        except services.ServiceError as exc:
            return EnrollPayload(user_errors=_as_user_errors(exc))

    @strawberry.mutation
    def like_course(self, info: Info, course_id: strawberry.ID) -> LikePayload:
        """Increment a course's like counter atomically."""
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

extensions = [
    QueryDepthLimiter(max_depth=5),
    MaxAliasesLimiter(max_alias_count=10),
    MaskErrors(should_mask_error=should_mask),
]
if not settings.graphql_introspection:
    extensions.append(DisableIntrospection())

schema = strawberry.Schema(query=Query, mutation=Mutation, extensions=extensions)
graphql_app = GraphQLRouter(schema, context_getter=get_context)
