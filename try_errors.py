"""try_errors.py — smoke-test REST error responses (Problem Details / RFC 9457).

Requires the API running on localhost:8000 with seed.sql loaded.

Run:  python try_errors.py
Expected output:
    ok   email already taken     409  https://example.com/problems/email-taken
    ok   already enrolled        409  https://example.com/problems/already-enrolled
    ok   unknown course          404  https://example.com/problems/course-not-found
    ok   unknown student         404  https://example.com/problems/student-not-found
    ok   name too short          422  ...
    5 of 5 as expected
"""

import httpx

BASE = "http://localhost:8000"

CASES: list[tuple[str, str, dict, int, str | None]] = [
    (
        "email already taken",
        "/students",
        {"name": "Aigerim Two", "email": "aigerim@example.com"},
        409,
        "https://example.com/problems/email-taken",
    ),
    (
        "already enrolled",
        "/enrollments",
        {"courseId": "ai-integration", "studentId": 3},
        409,
        "https://example.com/problems/already-enrolled",
    ),
    (
        "unknown course",
        "/enrollments",
        {"courseId": "nope", "studentId": 3},
        404,
        "https://example.com/problems/course-not-found",
    ),
    (
        "unknown student",
        "/enrollments",
        {"courseId": "web-security", "studentId": 999},
        404,
        "https://example.com/problems/student-not-found",
    ),
    (
        "name too short",
        "/students",
        {"name": "N", "email": "n@example.com"},
        422,
        None,  # Pydantic validation error — no problem+json type required
    ),
]

failed = 0
with httpx.Client(base_url=BASE, timeout=5) as client:
    for title, path, body, expected_status, expected_type in CASES:
        response = client.post(path, json=body)
        status_ok = response.status_code == expected_status
        type_ok = True
        if expected_type is not None:
            body_json = response.json()
            type_ok = body_json.get("type") == expected_type
        ok = status_ok and type_ok
        failed += not ok
        mark = "ok  " if ok else "FAIL"
        try:
            typ = response.json().get("type", response.text[:50])
        except Exception:
            typ = response.text[:50]
        print(f"{mark} {title:<22} {response.status_code}  {typ}")

print(f"\n{len(CASES) - failed} of {len(CASES)} as expected")
raise SystemExit(bool(failed))
