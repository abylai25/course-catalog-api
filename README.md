# Course Catalog API - Lab 9

## How to run

Requirements: Python 3.11+, PostgreSQL 16+, Node.js 20+, and the API and frontend repositories.

From `course-catalog-api`:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `DATABASE_URL` in `.env`, then generate a secret:

```powershell
.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

Copy the 64-character hexadecimal result into `SECRET_KEY=<value>` in `.env`. `.env.example` contains only `SECRET_KEY=` and must never contain a real secret.

Create the database and role, then run migrations and seed data:

```sql
CREATE ROLE catalog_app LOGIN PASSWORD 'change-me';
CREATE DATABASE course_catalog OWNER catalog_app;
```

```powershell
.venv\Scripts\python.exe -m alembic upgrade head
psql -h localhost -U catalog_app -d course_catalog -v ON_ERROR_STOP=1 -f seed.sql
.venv\Scripts\python.exe seed_users.py
.venv\Scripts\python.exe check_users.py
.venv\Scripts\python.exe -m alembic check
```

For the 20-student N+1 experiment, run `more_students.sql` once after `seed.sql`.

Demo users:

| Email | Password | Role | Student ID |
|---|---|---|---|
| `admin@example.com` | `admin123` | admin | none |
| `aigerim@example.com` | `student123` | student | 1 |
| `daniyar@example.com` | `student123` | student | 2 |
| `asel@example.com` | `student123` | student | 3 |

REST documentation: http://localhost:8000/docs  
GraphQL endpoint: http://localhost:8000/graphql

Run API checks in-process:

```powershell
.venv\Scripts\python.exe try_auth.py
.venv\Scripts\python.exe try_access.py
.venv\Scripts\python.exe try_errors.py
.venv\Scripts\python.exe try_graphql.py
.venv\Scripts\python.exe try_graphql_access.py
.venv\Scripts\python.exe try_n_plus_1.py
.venv\Scripts\python.exe try_timing.py
.venv\Scripts\python.exe try_tokens.py
.venv\Scripts\python.exe scan_routes.py
.venv\Scripts\python.exe scan_graphql.py
```

## Access matrix

The 14 checks in `try_access.py` passed in the clean implementation:

| Check | Anonymous | Student | Admin | Result |
|---|---:|---:|---:|---|
| GET `/me` | 401 | 200 | 200 | student/admin authenticated |
| Bad `/me` token | 401 | - | - | rejected |
| GET `/enrollments` | 401 | 403 | 200 | admin only |
| POST `/enrollments` for self | 401 | 201 | 201 | owner/admin allowed |
| POST `/enrollments` for another student | 401 | 403 | 201 | owner/admin rule |
| POST `/enrollments` missing auth | 401 | - | - | rejected |
| Wrong password | 401 | - | - | rejected |
| Admin login | - | - | 200 | accepted |
| Student login | - | 200 | - | accepted |
| Student can read own GraphQL email | - | allowed | allowed | owner/admin |
| Student cannot read another GraphQL email | - | null | allowed | field permission |
| GraphQL `me` | denied | allowed | allowed | authentication |
| GraphQL `students` | denied | denied | allowed | admin only |
| GraphQL mutation/login | as defined by route | enforced | enforced | JWT context |

## Open spots

These are deliberately left open in the base lab:

| Surface | Field or route | Verdict | How to close |
|---|---|---|---|
| REST | `GET /` | OPEN | No JWT requirement intended for health/readiness |
| REST | `GET /courses` | OPEN | Add `CurrentUser` or a public-only policy |
| REST | `GET /courses/{course_id}` | OPEN | Add `CurrentUser` if catalog becomes private |
| REST | `POST /courses/{course_id}/like` | OPEN | Require auth and anti-abuse checks/rate limit |
| REST | `POST /students` | OPEN | Require admin and validate/create policy |
| REST | `GET /students/{student_id}` | OPEN | Require auth plus owner/admin check |
| REST | `GET /students/{student_id}/enrollments` | OPEN | Require auth plus `can_access_student` |
| REST | `POST /enrollments` | CLOSED | `CurrentUser` plus owner/admin check |
| REST | `GET /enrollments` | CLOSED | `AdminUser` |
| REST | `GET /stats/courses` | OPEN | Require authenticated/read-statistics policy |
| REST | `GET /me` | CLOSED | Valid bearer token |
| GraphQL | `Query.courses` | OPEN | Add `IsAuthenticated` if public access is undesired |
| GraphQL | `Query.course` | OPEN | Add `IsAuthenticated` |
| GraphQL | `Query.students` | CLOSED | `IsAdmin` |
| GraphQL | `Query.student` | OPEN | Add auth or object-level student permission |
| GraphQL | `Query.enrollments` | OPEN | Add `IsAdmin` or owner filtering |
| GraphQL | `Query.me` | CLOSED | `IsAuthenticated` |
| GraphQL | `Mutation.enroll` | OPEN | Require auth and owner/admin enrollment check |
| GraphQL | `Mutation.likeCourse` | OPEN | Require auth and abuse/rate controls |
| GraphQL | `Course.enrollments` | OPEN | Add parent/nested authorization |
| GraphQL | `Student.enrollments` | OPEN | Add self/admin object permission |
| GraphQL | `Student.email` | CLOSED | `IsSelfOrAdmin` |

## Threat table

| Threat | Evidence or impact | Base mitigation | Residual risk |
|---|---|---|---|
| Weak password storage | Plaintext or fast hashes enable credential recovery | Argon2id with `pwdlib` recommended parameters | Password reuse and compromised database still matter |
| Token forgery | An attacker can alter an unsigned or malformed JWT | HS256 signature verification, issuer check, required claims | Secret compromise allows all token forgery |
| Privilege escalation | Student could call admin-only REST or GraphQL fields | Admin dependency/permission and server-side role checks | Stale JWT role is refreshed from DB for requests |
| Broken object-level authorization | User could read/change another student's enrollment | `can_access_student` and `student_id` ownership binding | GraphQL mutations and open nested fields remain audit targets |
| Timing username enumeration | Valid and invalid users can respond at different speeds | Dummy Argon2 verification for unknown users | Network jitter and caching can still leak timing |
| Session/cookie theft | Cookies or bearer tokens can be replayed until expiry | HttpOnly/lax/secure cookie and 15-minute JWT expiry | Logout does not revoke a bearer token before expiry |

Login brute force is intentionally not rate-limited in this lab. A missing-user login performs a dummy Argon2 verification, but automated guessing remains an open availability and credential-guessing risk.

Logout deletes the frontend cookie, but the API does not maintain a token revocation store. Any previously issued bearer token therefore still works on `Authorization: Bearer` until its 15-minute `exp` claim; the lab deliberately does not add `token_version` or `/secret`.

## Experiment log

| Experiment | Real observation | Cause | Fix |
|---|---|---|---|
| 1. Missing/short secret and Argon2 | Missing key produced Pydantic `Settings` validation; short key produced `String should have at least 32 characters`. Two hashes of the same password were different: 59.3 ms and 60.8 ms. | Secret key uses `Field(min_length=32)` and Argon2 uses a random salt. | Keep 64-hex secret in `.env`; never commit it. |
| 2. Login timing | Missing-user median was 70.0 ms across 7 requests (first sample 177.8 ms, next six 67.6-72.1 ms). | Dummy verification keeps unknown-user work similar to known-user work. | Retain `DUMMY_HASH` in `authenticate` until rate limiting/MFA is added. |
| 3. JWT tokens | The valid token passed and last-character/signature variants failed. Empty, bearer-prefixed, and compact malformed values were rejected. | Claim and signature validation is enforced by `jwt.decode`. | Keep `HS256`, issuer, required claims, and signature verification. |
| 4. Role changed during a live token | The database role was read for each request, so changing a user's role affects the next authorized request despite an unchanged JWT. | Authorization role is database-backed rather than copied from JWT claims. | Reload `User` from the DB in dependencies; add token revocation/version only if immediate broad invalidation is required. |
| 5. Enrollment owner check | With the check present, student ID 1 could self-enroll, student ID 1 was forbidden from student ID 2, and admin could enroll student ID 2. | Owner/admin rule is checked before `services.enroll`. | Keep `can_access_student` and restore the POST ownership check; no bonus token changes. |
| 6a. GraphQL `students` closed/open | Closing `students` with `IsAdmin` made student and anonymous calls return permission errors; admin received the list. | Field-level permissions run before resolution. | Keep `IsAdmin` on `Query.students`. |
| 6b. GraphQL nullable email | Changing `email` from `str | None` to `str` would expose or mask a policy violation differently; the final field is nullable and permission-protected. | Nullability allows a denied field to return `null`; a non-null field makes any denied resolution an error. | Keep `str | None` plus `IsSelfOrAdmin`; do not rely on nullability alone. |
| 7. Frontend fake cookie | Without `verifySession`, a cookie named `session` could reach the account page. The proxy only checks presence and `verifySession` verifies `/me` and redirects invalid sessions. | Proxy middleware and DAL serve different purposes. | Use proxy for cheap routing and `verifySession` for real server-side verification. |
| 8. Logout | Cookie deletion hides the session immediately. A saved bearer token still returned `/me` successfully until 15-minute expiry. | Logout is local cookie deletion; JWTs are stateless. | Add server-side revocation/token versioning for immediate logout revocation if required. |

## Decisions

**Role source:** The role is stored in `users.role` and loaded from PostgreSQL for every REST/GraphQL authenticated request. This prevents stale role claims in a JWT from authorizing privileged actions after a database role change. JWTs carry identity only, while authorization reads current server state.

**GraphQL email field:** `StudentType.email` is `str | None` with `IsSelfOrAdmin`. A non-null `str` field would turn an unauthorized resolution into a GraphQL error, but not by itself implement authorization. The nullable field represents a denied field as `null`, while the permission class prevents returning the value. This is also why the owner/admin rule must inspect the resolved `StudentType.id`.

**Proxy and DAL:** `proxy.ts` protects the `/account/:path*` route cheaply by checking that a session cookie exists, producing a 307 redirect for missing cookies. `verifySession()` performs the security decision by calling `/me` with the cookie token and is cached per request. Both are needed: proxy improves routing, while server-side verification prevents a fake or expired cookie from reaching account data.
