from fastapi.testclient import TestClient
from sqlalchemy import select

from main import app
from db import SessionLocal
from models import User
from models import Enrollment
from sqlalchemy import delete

client = TestClient(app)

with SessionLocal() as db:
    users = {
        email: db.scalar(select(User).where(User.email == email))
        for email in ("admin@example.com", "aigerim@example.com", "daniyar@example.com")
    }

from security import create_access_token

headers = {
    role: {"Authorization": f"Bearer {create_access_token(user.id)}"}
    for role, user in (
        ("admin", users["admin@example.com"]),
        ("aigerim", users["aigerim@example.com"]),
        ("daniyar", users["daniyar@example.com"]),
    )
}

checks: list[tuple[str, int, int]] = []

def check(label: str, actual: int, expected: int) -> None:
    checks.append((label, actual, expected))


check("student me", client.get("/me", headers=headers["aigerim"]).status_code, 200)
check("admin me", client.get("/me", headers=headers["admin"]).status_code, 200)
check("missing me", client.get("/me").status_code, 401)
check("bad me token", client.get("/me", headers={"Authorization": "Bearer bad"}).status_code, 401)

check("admin list enrollments", client.get("/enrollments", headers=headers["admin"]).status_code, 200)
check("student list enrollments", client.get("/enrollments", headers=headers["aigerim"]).status_code, 403)
check("missing list enrollments", client.get("/enrollments").status_code, 401)

check("student enroll self", client.post("/enrollments", json={"courseId": "web-security", "studentId": 1}, headers=headers["aigerim"]).status_code, 201)
check("student enroll other", client.post("/enrollments", json={"courseId": "web-security", "studentId": 2}, headers=headers["aigerim"]).status_code, 403)
check("admin enroll other", client.post("/enrollments", json={"courseId": "web-security", "studentId": 2}, headers=headers["admin"]).status_code, 201)
check("missing enroll", client.post("/enrollments", json={"courseId": "web-security", "studentId": 1}).status_code, 401)
check("student wrong password", client.post("/auth/login", data={"username": "aigerim@example.com", "password": "wrong"}).status_code, 401)
check("admin login", client.post("/auth/login", data={"username": "admin@example.com", "password": "admin123"}).status_code, 200)
check("student login", client.post("/auth/login", data={"username": "daniyar@example.com", "password": "student123"}).status_code, 200)

passed = sum(actual == expected for _, actual, expected in checks)
with SessionLocal() as db:
    db.execute(
        delete(Enrollment).where(Enrollment.course_id == "web-security")
    )
    db.commit()
for label, actual, expected in checks:
    print(f"{'ok  ' if actual == expected else 'FAIL'} {label:<30} {actual}")
print(f"\n{passed} of {len(checks)} as expected")
raise SystemExit(0 if passed == len(checks) else 1)
