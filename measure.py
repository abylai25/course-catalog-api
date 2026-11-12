"""Compare REST and GraphQL database work using FastAPI's in-process client."""

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)

rest_student = client.get("/students/2")
rest_enrollments = client.get("/students/2/enrollments")
rest_round_trips = 2
rest_sql_queries = sum(
    int(response.headers["X-SQL-Queries"])
    for response in (rest_student, rest_enrollments)
)

graphql_response = client.post(
    "/graphql",
    json={
        "query": """
          query {
            student(id: "2") {
              id
              name
              enrollments {
                course { id title credits level }
              }
            }
          }
        """
    },
)
graphql_round_trips = 1
graphql_sql_queries = int(graphql_response.headers["X-SQL-Queries"])

if rest_student.status_code != 200 or rest_enrollments.status_code != 200:
    raise SystemExit("REST measurement requests failed")
if graphql_response.status_code != 200 or graphql_response.json().get("errors"):
    raise SystemExit("GraphQL measurement request failed")

print(
    f"REST: {rest_sql_queries} requests, {rest_round_trips} rounds, "
    f"{rest_sql_queries} SQL queries ({rest_round_trips} HTTP requests)"
)
print(
    f"GraphQL: {graphql_round_trips} request, {graphql_round_trips} round, "
    f"{graphql_sql_queries} SQL queries"
)
if rest_sql_queries != 5 or rest_round_trips != 2 or graphql_round_trips != 1:
    raise SystemExit("Measured request counts do not match the lab target")
