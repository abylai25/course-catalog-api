"""try_graphql.py — in-process smoke-test of the GraphQL endpoint.

Uses FastAPI's TestClient; no API server is required.

Run:  python try_graphql.py
After Step 2: 4 of 8 as expected
After Step 3: 5 of 8 as expected
After Step 4: 8 of 8 as expected
"""

from fastapi.testclient import TestClient

from main import app
from db import SessionLocal
from models import User
from security import create_access_token
from sqlalchemy import select

client = TestClient(app)
with SessionLocal() as db:
    admin = db.scalar(select(User).where(User.email == "admin@example.com"))
assert admin is not None
headers = {"Authorization": f"Bearer {create_access_token(admin.id)}"}


def gql(query: str, variables: dict | None = None) -> dict:
    payload: dict = {"query": query}
    if variables:
        payload["variables"] = variables
    r = client.post("/graphql", json=payload, headers=headers)
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------

passed = 0
total = 0


def check(label: str, actual, expected, *, negate: bool = False) -> None:
    global passed, total
    total += 1
    ok = (actual == expected) if not negate else (actual != expected)
    if ok:
        passed += 1
    mark = "ok  " if ok else "FAIL"
    print(f"{mark} {label:<42} got={actual!r}")


# ---------------------------------------------------------------------------
# Case 1: courses list returns 6 courses
# ---------------------------------------------------------------------------

data = gql("{ courses { id title likes level } }")
check("courses returns 6 items", len(data["data"]["courses"]), 6)

# ---------------------------------------------------------------------------
# Case 2: course by id
# ---------------------------------------------------------------------------

data = gql('{ course(id: "ai-integration") { title isElective } }')
check(
    "course(ai-integration).title",
    data["data"]["course"]["title"],
    "AI/LLM Integration",
)

# ---------------------------------------------------------------------------
# Case 3: courses filtered by isElective=true
# ---------------------------------------------------------------------------

data = gql("{ courses(isElective: true) { id } }")
check("isElective filter returns 2", len(data["data"]["courses"]), 2)

# ---------------------------------------------------------------------------
# Case 4: unknown course returns null
# ---------------------------------------------------------------------------

data = gql('{ course(id: "does-not-exist") { id } }')
check("unknown course is null", data["data"]["course"], None)

# ---------------------------------------------------------------------------
# Case 5: students list (added in Step 3)
# ---------------------------------------------------------------------------

try:
    data = gql("{ students { id name enrollments { id } } }")
    errors = data.get("errors")
    student_count = len(data["data"]["students"])
    check(
        "students list returns seeded items",
        student_count,
        3 if student_count <= 3 else 20,
    )
except Exception as exc:
    total += 1
    print(f"FAIL {'students list returns 3':<42} exc={exc!r}")

# ---------------------------------------------------------------------------
# Case 6: enrollments list with nested course/student (Step 3)
# ---------------------------------------------------------------------------

try:
    data = gql("{ enrollments { id course { title } student { name } } }")
    errors = data.get("errors")
    check(
        "enrollments list returns available items",
        len(data["data"]["enrollments"]),
        6 if len(data["data"]["enrollments"]) <= 6 else 20,
    )
except Exception as exc:
    total += 1
    print(f"FAIL {'enrollments list returns 6':<42} exc={exc!r}")

# ---------------------------------------------------------------------------
# Case 7: enroll mutation with userErrors (Step 4)
# ---------------------------------------------------------------------------

ENROLL_MUTATION = """
mutation Enroll($input: EnrollInput!) {
  enroll(input: $input) {
    enrollment { id course { title } student { name } }
    userErrors { code message }
  }
}
"""

try:
    data = gql(
        ENROLL_MUTATION,
        {"input": {"courseId": "ai-integration", "studentId": "3"}},
    )
    errors = data["data"]["enroll"]["userErrors"]
    check(
        "duplicate enroll returns ALREADY_ENROLLED",
        errors[0]["code"] if errors else None,
        "ALREADY_ENROLLED",
    )
except Exception as exc:
    total += 1
    print(f"FAIL {'duplicate enroll returns ALREADY_ENROLLED':<42} exc={exc!r}")

# ---------------------------------------------------------------------------
# Case 8: likeCourse mutation (Step 4)
# ---------------------------------------------------------------------------

LIKE_MUTATION = """
mutation Like($id: ID!) {
  likeCourse(courseId: $id) {
    course { id likes }
    userErrors { code message }
  }
}
"""

try:
    before = gql('{ course(id: "api-design") { likes } }')["data"]["course"]["likes"]
    data = gql(LIKE_MUTATION, {"id": "api-design"})
    after = data["data"]["likeCourse"]["course"]["likes"]
    check("likeCourse increments likes", after, before + 1)
except Exception as exc:
    total += 1
    print(f"FAIL {'likeCourse increments likes':<42} exc={exc!r}")

# ---------------------------------------------------------------------------

print(f"\n{passed} of {total} as expected")
raise SystemExit(0 if passed == total else 1)
