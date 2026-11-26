"""Probe GraphQL field authentication coverage."""
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)
fields = [
    ("Query.courses", "{ courses { id } }"),
    ("Query.course", '{ course(id: "modern-frontend") { id } }'),
    ("Query.students", "{ students { id } }"),
    ("Query.student", "{ student(id: 1) { id } }"),
    ("Query.enrollments", "{ enrollments { id } }"),
    ("Query.me", "{ me { id } }"),
    ("Mutation.enroll", 'mutation { enroll(input: {courseId: "web-security", studentId: 1}) { enrollment { id } } }'),
    ("Mutation.likeCourse", 'mutation { likeCourse(courseId: "web-security") { course { id } } }'),
    ("Course.enrollments", "{ courses { enrollments { id } } }"),
    ("Student.enrollments", "{ student(id: 1) { enrollments { id } } }"),
    ("Student.email", "{ student(id: 1) { email } }"),
]

closed = 0
open_count = 0
for index, (name, query) in enumerate(fields, 1):
    response = client.post("/graphql", json={"query": query})
    body = response.json()
    has_permission_error = any(
        "Authentication required" in str(error.get("message", ""))
        or "Admin role required" in str(error.get("message", ""))
        or "view only" in str(error.get("message", "").lower())
        for error in body.get("errors", [])
    )
    verdict = "CLOSED" if has_permission_error else "OPEN"
    if has_permission_error:
        closed += 1
    else:
        open_count += 1
    print(f"{index:02} {name:<24} {verdict}")

print(f"\n11 GraphQL fields; {closed} closed; {open_count} open")
