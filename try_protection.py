"""Exercise GraphQL limits and error masking without starting a server."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)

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
    response = client.post("/graphql", json={"query": query})
    errors = response.json().get("errors", [])
    ok = response.status_code == 200 and errors and expected.lower() in str(errors).lower()
    failed += not ok
    print(f"{'ok' if ok else 'FAIL'} {label}: {errors or 'not rejected'}")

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
    )
masked = response.json().get("errors", [])
ok = (
    response.status_code == 200
    and masked
    and masked[0]["message"] == "Unexpected error."
    and "private details" not in str(masked)
)
failed += not ok
print(f"{'ok' if ok else 'FAIL'} internal errors are masked: {masked}")

raise SystemExit(bool(failed))
