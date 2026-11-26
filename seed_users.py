from sqlalchemy import select

from db import SessionLocal
from models import Student, User
from security import password_hash


USERS = [
    ("admin@example.com", "admin123", "admin", None),
    ("aigerim@example.com", "student123", "student", 1),
    ("daniyar@example.com", "student123", "student", 2),
    ("asel@example.com", "student123", "student", 3),
]


def main() -> None:
    with SessionLocal() as db:
        for email, password, role, student_id in USERS:
            existing = db.scalar(select(User).where(User.email == email))
            if existing is not None:
                existing.password_hash = password_hash.hash(password)
                existing.role = role
                existing.student_id = student_id
            else:
                db.add(
                    User(
                        email=email,
                        password_hash=password_hash.hash(password),
                        role=role,
                        student_id=student_id,
                    )
                )
        db.commit()


if __name__ == "__main__":
    main()
