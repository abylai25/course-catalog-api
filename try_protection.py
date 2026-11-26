"""Exercise GraphQL limits and error masking without starting a server."""

import logging
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from main import app
from db import SessionLocal
from models import User
from security import create_access_token

logging.disable(logging.CRITICAL)

client = TestClient(app)
with SessionLocal() as db:
    admin = db.scalar(select(User).where(User.email == "admin@example.com"))
assert admin is not None
headers = {"Authorization": f"Bearer {create_access_token(admin.id)}"}

deep_query = """
{
  courses {
    enrollments {
      course {
        enrollments {
          student {
            enrollments { id }
          }
        }
      }
    }
  }
}
"""
alias_query = "query { " + " ".join(
    f"course{index}: course(id: \"api-design\") {{ id }}" for index in range(11)
) + " }"
dangerous_queries = [
    ("depth limit", deep_query, "depth"),
    ("alias limit", alias_query, "alias"),
    ("excessive course limit", "{ courses(limit: 101) { id } }", "limit must"),
    ("zero student limit", "{ students(limit: 0) { id } }", "limit must"),
    ("invalid student id", '{ student(id: "not-an-int") { id } }', "Invalid ID"),
    (
        "invalid enrollment student id",
        'mutation { enroll(input: {courseId: "api-design", studentId: "nope"}) '
        "{ userErrors { code } } }",
        "Invalid ID",
    ),
]

failed = 0
for label, query, expected in dangerous_queries:
    response = client.post("/graphql", json={"query": query}, headers=headers)
    errors = response.json().get("errors", [])
    ok = response.status_code == 200 and errors and expected.lower() in str(errors).lower()
    failed += not ok
    message = errors[0]["message"] if errors else "not rejected"
    print(f"{'ok' if ok else 'FAIL'} {label}: {message}")

with patch("services.like_course", side_effect=RuntimeError("private details")):
    response = client.post(
        "/graphql",
        json={
            "query": """
              mutation {
                likeCourse(courseId: "api-design") {
                  userErrors { code }
                }
              }
            """
        },
        headers=headers,
    )
masked = response.json().get("errors", [])
ok = (
    response.status_code == 200
    and masked
    and masked[0]["message"] == "Unexpected error."
    and "private details" not in str(masked)
)
failed += not ok
message = masked[0]["message"] if masked else "no error returned"
print(f"{'ok' if ok else 'FAIL'} internal errors are masked: {message}")

raise SystemExit(bool(failed))
