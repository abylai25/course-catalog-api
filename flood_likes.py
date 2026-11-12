"""Confirm the alias limit rejects a batch of likes before any SQL executes."""

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)
fields = " ".join(
    f"like{index}: likeCourse(courseId: \"api-design\") {{ course {{ id likes }} }}"
    for index in range(12)
)
response = client.post("/graphql", json={"query": f"mutation {{ {fields} }}"})
errors = response.json().get("errors", [])
sql_queries = response.headers.get("X-SQL-Queries")

ok = (
    response.status_code == 200
    and bool(errors)
    and sql_queries == "0"
)
print(f"{'ok' if ok else 'FAIL'} 12 aliased likes rejected; SQL queries: {sql_queries}")
if errors:
    print(errors[0]["message"])
raise SystemExit(0 if ok else 1)
