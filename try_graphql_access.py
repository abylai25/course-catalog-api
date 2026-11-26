from fastapi.testclient import TestClient
from sqlalchemy import select

from main import app
from db import SessionLocal
from models import User
from security import create_access_token

client = TestClient(app)

with SessionLocal() as db:
    users = {
        email: db.scalar(select(User).where(User.email == email))
        for email in ("admin@example.com", "aigerim@example.com")
    }
admin = users["admin@example.com"]
student = users["aigerim@example.com"]
admin_headers = {"Authorization": f"Bearer {create_access_token(admin.id)}"}
student_headers = {"Authorization": f"Bearer {create_access_token(student.id)}"}

checks = []

def gql(query: str, headers: dict | None = None):
    return client.post("/graphql", json={"query": query}, headers=headers)

def check(label: str, ok: bool):
    checks.append(ok)
    print(f"{'ok  ' if ok else 'FAIL'} {label}")

check("me anonymous denied", gql("{ me { id email role } }").json().get("errors") is not None)
check("me student allowed", gql("{ me { id email role } }", student_headers).json()["data"]["me"]["role"] == "student")
check("me admin allowed", gql("{ me { id email role } }", admin_headers).json()["data"]["me"]["role"] == "admin")
check("students admin allowed", gql("{ students { id name } }", admin_headers).json()["data"]["students"] is not None)
student_students = gql("{ students { id name } }", student_headers).json()
check("students student denied", student_students.get("data") is None or student_students["data"].get("students") is None)
check("students anonymous denied", gql("{ students { id name } }").json().get("errors") is not None)
check("student email self allowed", gql("{ student(id: 1) { email } }", student_headers).json()["data"]["student"]["email"] == "aigerim@example.com")
other_email = gql("{ student(id: 2) { email } }", student_headers).json()["data"]["student"]["email"]
check("student email other denied", other_email is None)
check("student email admin allowed", gql("{ student(id: 2) { email } }", admin_headers).json()["data"]["student"]["email"] == "daniyar@example.com")

passed = sum(checks)
print(f"\n{passed} of {len(checks)} as expected")
raise SystemExit(0 if passed == len(checks) else 1)
