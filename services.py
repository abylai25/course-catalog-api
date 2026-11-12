"""services.py — shared business-logic layer used by REST and GraphQL.

Separating mutations from route handlers means every transport (HTTP, GraphQL)
gets the same error codes and the same constraint-to-code mapping.
"""

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import Course, Enrollment, Student

# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

# Maps PostgreSQL constraint names to (code, human message).
CONSTRAINT_ERRORS: dict[str, tuple[str, str]] = {
    "students_email_key": (
        "EMAIL_TAKEN",
        "Student with this email already exists",
    ),
    "enrollments_course_id_student_id_key": (
        "ALREADY_ENROLLED",
        "Student is already enrolled in this course",
    ),
    "enrollments_course_id_fkey": (
        "COURSE_NOT_FOUND",
        "Course not found",
    ),
    "enrollments_student_id_fkey": (
        "STUDENT_NOT_FOUND",
        "Student not found",
    ),
}


class ServiceError(Exception):
    """Domain error with a machine-readable code and a human message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def commit(db: Session) -> None:
    """Commit the session and translate known constraint violations.

    Rolls back the session before raising so callers receive a clean session.
    Unknown IntegrityErrors are re-raised unchanged so they surface as 500.
    """
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint in CONSTRAINT_ERRORS:
            code, message = CONSTRAINT_ERRORS[constraint]
            raise ServiceError(code, message) from exc
        raise


# ---------------------------------------------------------------------------
# Mutations
# ---------------------------------------------------------------------------


def create_student(db: Session, *, name: str, email: str) -> Student:
    """Insert a new student row and return the ORM instance."""
    student = Student(name=name, email=email)
    db.add(student)
    commit(db)
    return student


def enroll(db: Session, *, course_id: str, student_id: int) -> Enrollment:
    """Create an enrollment row and return the ORM instance."""
    enrollment = Enrollment(course_id=course_id, student_id=student_id)
    db.add(enrollment)
    commit(db)
    return enrollment


def like_course(db: Session, *, course_id: str) -> Course:
    """Increment Course.likes atomically and return the updated row.

    Uses UPDATE … RETURNING so a single round-trip both increments and fetches
    the updated row.  Raises ServiceError("COURSE_NOT_FOUND", …) when the
    course does not exist.
    """
    stmt = (
        update(Course)
        .where(Course.id == course_id)
        .values(likes=Course.likes + 1)
        .returning(Course)
    )
    course = db.scalars(stmt).one_or_none()
    if course is None:
        raise ServiceError("COURSE_NOT_FOUND", "Course not found")
    db.commit()
    return course
