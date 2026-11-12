import time
from typing import Annotated, Literal

import problem
import counter
from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from graphql_api import graphql_app
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import services
from db import get_db
from models import Course, Enrollment, Student
from schemas import (
    CourseOut,
    CourseStats,
    EnrollmentDetail,
    EnrollmentIn,
    EnrollmentOut,
    StudentIn,
    StudentCourseOut,
    StudentOut,
)

app = FastAPI(title="Course Catalog API")

problem.install(app)
counter.install(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(graphql_app, prefix="/graphql")

SessionDep = Annotated[Session, Depends(get_db)]


def pagination(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> tuple[int, int]:
    """Convert page/page_size into (offset, limit) for SQLAlchemy."""
    return (page - 1) * page_size, page_size


PaginationDep = Annotated[tuple[int, int], Depends(pagination)]


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


@app.get("/")
def read_root():
    return {"message": "Course Catalog API is running"}


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------


@app.get("/courses", response_model=list[CourseOut])
def list_courses(
    db: SessionDep,
    page: PaginationDep,
    is_elective: bool | None = None,
    level: str | None = None,
    sort: Literal["popular", "title"] = "popular",
):
    """List courses with optional filtering, sorting, and pagination."""
    time.sleep(0.2)

    stmt = select(Course)
    if is_elective is not None:
        stmt = stmt.where(Course.is_elective == is_elective)
    if level is not None:
        stmt = stmt.where(Course.level == level)
    if sort == "title":
        stmt = stmt.order_by(Course.title, Course.id)
    else:
        stmt = stmt.order_by(Course.likes.desc(), Course.id)

    offset, limit = page
    stmt = stmt.offset(offset).limit(limit)
    return db.scalars(stmt).all()


@app.get("/courses/{course_id}", response_model=CourseOut)
def get_course(course_id: str, db: SessionDep):
    """Fetch a single course by its primary-key id."""
    course = db.get(Course, course_id)
    if course is None:
        raise services.ServiceError("COURSE_NOT_FOUND", "Course not found")
    return course


@app.post("/courses/{course_id}/like", response_model=CourseOut)
def like_course(course_id: str, db: SessionDep):
    """Increment a course's like counter atomically."""
    return services.like_course(db, course_id=course_id)


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------


@app.post("/students", response_model=StudentOut, status_code=201)
def create_student(data: StudentIn, db: SessionDep):
    """Create a new student.  Returns 409 if the email is already registered."""
    return services.create_student(db, name=data.name, email=str(data.email))


@app.get("/students/{student_id}", response_model=StudentOut)
def get_student(student_id: int, db: SessionDep):
    student = db.get(Student, student_id)
    if student is None:
        raise services.ServiceError("STUDENT_NOT_FOUND", "Student not found")
    return student


@app.get(
    "/students/{student_id}/enrollments",
    response_model=list[StudentCourseOut],
)
def list_student_enrollments(student_id: int, db: SessionDep):
    return [
        StudentCourseOut(
            course_id=row["course_id"],
            title=row["course_title"],
            credits=row["course_credits"],
            level=row["course_level"],
        )
        for row in enrollment_details(db, student_id=student_id)
    ]


# ---------------------------------------------------------------------------
# Enrollments
# ---------------------------------------------------------------------------


@app.post("/enrollments", response_model=EnrollmentOut, status_code=201)
def create_enrollment(data: EnrollmentIn, db: SessionDep):
    """Enroll a student in a course."""
    return services.enroll(db, course_id=data.course_id, student_id=data.student_id)


def enrollment_details(
    db: Session,
    student_id: int | None = None,
) -> list[dict[str, object]]:
    """Build enrollment records with course details for the REST endpoints."""
    stmt = (
        select(Enrollment, Student.name)
        .join(Enrollment.student)
        .order_by(Enrollment.id)
    )
    if student_id is not None:
        stmt = stmt.where(Enrollment.student_id == student_id)

    details: list[dict[str, object]] = []
    for enrollment, student_name in db.execute(stmt).all():
        course = db.get(Course, enrollment.course_id)
        if course is None:
            raise services.ServiceError("COURSE_NOT_FOUND", "Course not found")
        details.append(
            {
                "id": enrollment.id,
                "course_id": enrollment.course_id,
                "course_title": course.title,
                "course_credits": course.credits,
                "course_level": course.level,
                "student_id": enrollment.student_id,
                "student_name": student_name,
                "enrolled_at": enrollment.enrolled_at,
            }
        )
    return details


@app.get("/enrollments", response_model=list[EnrollmentDetail])
def list_enrollments(db: SessionDep):
    """List all enrollments with their course and student details."""
    return enrollment_details(db)


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------


@app.get("/stats/courses", response_model=list[CourseStats])
def course_stats(db: SessionDep):
    """Return enrollment counts per course, including courses with 0 enrollments."""
    stmt = (
        select(
            Course.id.label("course_id"),
            func.count(Enrollment.id).label("enrolled"),
        )
        .outerjoin(Course.enrollments)
        .group_by(Course.id)
        .order_by(func.count(Enrollment.id).desc(), Course.id)
    )
    return db.execute(stmt).mappings().all()
