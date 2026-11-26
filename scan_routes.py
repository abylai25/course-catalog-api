"""Scan REST route authentication coverage."""
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)
routes = [
    ("GET", "/"),
    ("GET", "/courses"),
    ("GET", "/courses/modern-frontend"),
    ("POST", "/courses/modern-frontend/like"),
    ("POST", "/students"),
    ("GET", "/students/1"),
    ("GET", "/students/1/enrollments"),
    ("POST", "/enrollments"),
    ("GET", "/enrollments"),
    ("GET", "/stats/courses"),
    ("GET", "/me"),
]


def probe(method: str, path: str):
    if method == "POST":
        body = {"courseId": "web-security", "studentId": 1} if path == "/enrollments" else (
            {"name": "Scanner", "email": "scanner@example.invalid"} if path == "/students" else {}
        )
        return client.request(method, path, json=body)
    return client.request(method, path)


open_count = 0
for index, (method, path) in enumerate(routes, 1):
    response = probe(method, path)
    opened = response.status_code != 401
    open_count += opened
    verdict = "OPEN" if opened else "CLOSED"
    print(f"{index:02} {method:<4} {path:<32} {verdict:<6} HTTP {response.status_code}")

print(f"\n11 REST routes; {open_count} open; {11 - open_count} closed")
