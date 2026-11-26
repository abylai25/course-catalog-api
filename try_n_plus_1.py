"""try_n_plus_1.py — measure SQL queries for two nested GraphQL queries.

Shows the N+1 problem before DataLoaders (Step 5) and verifies it is fixed
after DataLoaders (Step 6).

Uses FastAPI's TestClient; no API server is required.

Before DataLoaders (seed only, 3 students):
  Query A (students→enrollments):  7 SQL queries
  Query B (enrollments→course+student): 7 SQL queries

Before DataLoaders (seed + more_students.sql, 20 students):
  Query A: 27 SQL queries
  Query B: 24 SQL queries

After DataLoaders (20 students):
  Query A: 3 SQL queries
  Query B: 3 SQL queries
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


def gql(query: str) -> tuple[dict, int]:
    """Return (body, SQL count) for an in-process GraphQL POST."""
    r = client.post("/graphql", json={"query": query}, headers=headers)
    r.raise_for_status()
    sql = int(r.headers.get("x-sql-queries", "-1"))
    return r.json(), sql


# ---------------------------------------------------------------------------
# Query A: list all students and their enrollments (students → enrollments)
# ---------------------------------------------------------------------------
QUERY_A = """
{
  students(limit: 100) {
    id
    name
    enrollments {
      id
      course { title }
    }
  }
}
"""

# ---------------------------------------------------------------------------
# Query B: list all enrollments with nested course and student
# ---------------------------------------------------------------------------
QUERY_B = """
{
  enrollments(limit: 100) {
    id
    enrolledAt
    course { id title }
    student { id name }
  }
}
"""

data_a, sql_a = gql(QUERY_A)
data_b, sql_b = gql(QUERY_B)

n_students = len(data_a["data"]["students"])
n_enrollments = len(data_b["data"]["enrollments"])

print(f"Query A  students={n_students:<3}  SQL queries: {sql_a}")
print(f"Query B  enrollments={n_enrollments:<3}  SQL queries: {sql_b}")

if (
    data_a.get("errors")
    or data_b.get("errors")
    or n_students != 20
    or n_enrollments != 40
    or sql_a != 4
    or sql_b != 4
):
    print(
          "Expected 20 students, 40 enrollments, and 4 SQL queries per authenticated query; "
        f"got {n_students}, {n_enrollments}, {sql_a}, and {sql_b}."
    )
    raise SystemExit(1)
