from sqlalchemy import select

from db import SessionLocal
from models import User
from security import password_hash


EXPECTED = {
    "admin@example.com": ("admin", None),
    "aigerim@example.com": ("student", 1),
    "daniyar@example.com": ("student", 2),
    "asel@example.com": ("student", 3),
}


with SessionLocal() as db:
    users = db.scalars(select(User).order_by(User.id)).all()
    passed = 0
    for user in users:
        expected = EXPECTED.get(user.email)
        if expected is not None:
            ok = (user.role, user.student_id) == expected
            passed += ok
            print(
                f"{'ok  ' if ok else 'FAIL'} {user.email:<24} "
                f"role={user.role:<7} studentId={user.student_id}"
            )
    print(f"\n{passed} of 4 as expected")
    raise SystemExit(0 if passed == 4 and len(users) == 4 else 1)
