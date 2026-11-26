import statistics
import time

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)

with_dummy: list[float] = []
for _ in range(7):
    start = time.perf_counter()
    client.post("/auth/login", data={"username": "missing@example.com", "password": "wrong"})
    with_dummy.append((time.perf_counter() - start) * 1000)

print(f"missing-user median with DUMMY_HASH: {statistics.median(with_dummy):.1f} ms")
print(f"samples ms: {', '.join(f'{value:.1f}' for value in with_dummy)}")
