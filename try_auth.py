"""In-process authentication smoke tests."""
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)
cases = []


def check(label: str, response, expected: int) -> None:
    ok = response.status_code == expected
    cases.append(ok)
    print(f"{'ok  ' if ok else 'FAIL'} {label:<32} {response.status_code}")


check("missing login credentials", client.post("/auth/login"), 422)
check("bad password", client.post("/auth/login", data={"username": "aigerim@example.com", "password": "wrong"}), 401)
check("student login", client.post("/auth/login", data={"username": "aigerim@example.com", "password": "student123"}), 200)
check("admin login", client.post("/auth/login", data={"username": "admin@example.com", "password": "admin123"}), 200)
check("missing /me token", client.get("/me"), 401)

student_login = client.post("/auth/login", data={"username": "aigerim@example.com", "password": "student123"})
student_token = student_login.json()["access_token"]
check("student /me", client.get("/me", headers={"Authorization": f"Bearer {student_token}"}), 200)

passed = sum(cases)
print(f"\n{passed} of {len(cases)} as expected")
raise SystemExit(0 if passed == len(cases) else 1)
