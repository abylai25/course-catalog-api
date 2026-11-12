# Course Catalog API — Lab 8

**Stack:** Python 3.11+ · FastAPI · SQLAlchemy 2 · PostgreSQL · Alembic · Strawberry GraphQL

The project exposes the same course catalog through REST and GraphQL. REST
routes are useful for simple resources; GraphQL lets a client request nested
student, enrollment, and course data in one HTTP round trip.

## How to run

### Requirements and configuration

- Python 3.11 or newer
- PostgreSQL 16 or newer
- Node.js and npm for the Next.js frontend

From PowerShell:

```powershell
cd course-catalog-api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `DATABASE_URL` in the local `.env` to the PostgreSQL `course_catalog`
database. `GRAPHQL_INTROSPECTION` defaults to `true`; set it to `false` for
deployments where schema discovery should be disabled. Never commit `.env`.

To create a clean training database, connect as a PostgreSQL administrator:

```sql
DROP DATABASE IF EXISTS course_catalog WITH (FORCE);
CREATE DATABASE course_catalog OWNER catalog_app;
```

Then apply the migrations, load the seed rows, and compare the schema:

```powershell
alembic upgrade head
psql -h localhost -U catalog_app -d course_catalog -v ON_ERROR_STOP=1 -f seed.sql
alembic check
```

The API tests use FastAPI's in-process `TestClient`; no server is needed:

```powershell
& ".\.venv\Scripts\python.exe" try_errors.py
& ".\.venv\Scripts\python.exe" try_graphql.py
& ".\.venv\Scripts\python.exe" try_n_plus_1.py
& ".\.venv\Scripts\python.exe" try_protection.py
& ".\.venv\Scripts\python.exe" flood_likes.py
& ".\.venv\Scripts\python.exe" measure.py
```

For the 20-student batching experiment, run `more_students.sql` once after
`seed.sql`. To restore the six-course, three-student baseline, run `seed.sql`
again.

The frontend reads the backend URL from `course-catalog/.env.local`:

```text
API_URL=http://localhost:8000
```

Do not commit `.env.local`. Install the frontend dependencies with `npm ci`;
type-check with `npx tsc --noEmit`. The comparison pages are `/my-courses-rest`
and `/my-courses`.

## What changed in the API

### REST routes

| Method and path | Behavior |
|---|---|
| `GET /courses` | List and filter courses; supports pagination, level, elective, and sorting filters. |
| `GET /courses/{course_id}` | Get one course or return a `COURSE_NOT_FOUND` problem. |
| `POST /courses/{course_id}/like` | Atomically increment likes. |
| `POST /students` | Create a student. |
| `GET /students/{student_id}` | Return one student or a `STUDENT_NOT_FOUND` problem. |
| `GET /students/{student_id}/enrollments` | Return enrolled course IDs, titles, credits, and levels. |
| `POST /enrollments` | Enroll a student; constraint failures map to Problem Details. |
| `GET /enrollments` | Return enrollment, course, and student details. |
| `GET /stats/courses` | Return enrollment counts per course. |

JSON request and response fields use camelCase. SQLAlchemy statements are
counted per request and returned in the `X-SQL-Queries` response header.

### GraphQL

The Strawberry schema includes `Course`, `Student`, and `Enrollment` types,
their nested relationships, and the `enroll` and `likeCourse` mutations.
Request-scoped DataLoaders batch lookups for courses, students, and enrollments
and preserve the input key order. Mutations return domain failures in
`userErrors`.

GraphQL requests are limited to depth 5 and 10 aliases. List limits must be
between 1 and 100. Invalid student IDs produce a GraphQL error, internal
resolver exceptions are masked as `Unexpected error.`, and introspection can
be disabled with `GRAPHQL_INTROSPECTION=false`.

## Example queries

### REST

```http
GET /students/2
GET /students/2/enrollments
```

The second response contains entries such as:

```json
{
  "courseId": "modern-frontend",
  "title": "Modern Frontend: React & Next.js",
  "credits": 5,
  "level": "intermediate"
}
```

### GraphQL: one request for a student's courses

```graphql
query MyCourses {
  student(id: "2") {
    id
    name
    enrollments {
      course {
        id
        title
        credits
        level
      }
    }
  }
}
```

### GraphQL: enroll and handle domain errors

```graphql
mutation Enroll($input: EnrollInput!) {
  enroll(input: $input) {
    enrollment { id }
    userErrors { code message }
  }
}
```

Variables:

```json
{
  "input": {
    "courseId": "api-design",
    "studentId": "2"
  }
}
```

## REST vs GraphQL comparison

Measurements are from `measure.py`, `try_n_plus_1.py`, and `TestClient`
responses on the seeded data plus `more_students.sql` (20 students and 40
enrollments). “SQL” is the `X-SQL-Queries` count; an HTTP round trip is one
client request.

| Scenario | REST requests / SQL | GraphQL requests / SQL | Result |
|---|---:|---:|---|
| Student 2 and their course details | 2 / 5 | 1 / 3 | GraphQL needs one HTTP round trip and two fewer SQL statements. |
| 20 students → enrollments → courses | Not exposed as one equivalent REST list | 1 / 3 | DataLoader keeps SQL work constant as student count grows. |
| 40 enrollments → course and student | 1 / 7 | 1 / 3 | GraphQL batches the related course and student rows. |
| List courses | 1 / 1 | 1 / 1 | Both transports use one request and one SQL statement. |
| Get student 2 | 1 / 1 | 1 / 1 | Both are equivalent for a single resource. |
| Invalid list limit | 1 / 0 | 1 / 0 | Both APIs reject invalid input before executing SQL. |
| Query deeper than five levels | Not applicable | 1 / 0 | GraphQL rejects the operation before resolver SQL. |
| Twelve aliased likes | 12 individual requests | 1 / 0 | GraphQL rejects more than ten aliases before any mutation executes. |

The measurements distinguish database statements from HTTP round trips:
GraphQL reduces round trips for nested data, while DataLoaders reduce its
database work from N+1 behavior to a fixed three statements. REST remains
simple for resource-oriented requests; its per-enrollment course lookups make
the current comparison endpoint intentionally visible as an N+1 example.

## Experiment log

1. **REST errors and shared services.** Ran the error smoke tests through
   `TestClient`; duplicate email/enrollment and missing related records return
   their expected Problem Details statuses, while a short name is rejected
   before SQL.
2. **Course GraphQL queries.** Queried the course list, a course by ID, an
   elective filter, and an unknown ID. The unknown course resolves to `null`.
3. **Nested graph relationships.** Queried students with enrollments and
   enrollments with their course and student. Request-scoped context provides
   four loaders for those relationships.
4. **GraphQL mutations.** Duplicate enrollment returns `ALREADY_ENROLLED` in
   `userErrors`; a valid `likeCourse` request increments likes atomically.
5. **N+1 baseline.** Before batching, the recorded 20-student run required 27
   SQL statements for students → enrollments and 24 for enrollments → course
   and student.
6. **DataLoader batching.** Repeated both nested queries with 20 students and
   40 enrollments. Each returned the correct rows with exactly 3 SQL
   statements: one root query and one batch query per relationship level.
7. **GraphQL protections.** Tested excessive depth, 11 aliases, invalid list
   limits, invalid student IDs, disabled introspection, and a forced internal
   resolver exception. Twelve aliased likes were rejected with
   `X-SQL-Queries: 0`; the forced exception was returned as `Unexpected error.`
8. **REST and GraphQL pages.** Compared the student-2 flows, then implemented
   `/my-courses-rest` and `/my-courses`. `measure.py` measured REST at 5 SQL
   statements over 2 HTTP round trips and GraphQL at 3 SQL statements over
   1 HTTP round trip.

## Decisions

1. **Why use DataLoaders instead of ORM lazy loading?** Lazy relationship
   access creates one SQL query per parent. A loader batches all pending keys
   for that request and aligns results with the original keys, so query counts
   remain bounded without a cross-request cache.
2. **Why keep both REST and GraphQL?** REST gives direct, predictable resource
   endpoints; GraphQL is useful when a screen needs related objects in a
   client-defined shape. Keeping both lets the project compare their request
   patterns without forcing one transport on every client.
3. **Why reject expensive operations and mask internal errors?** Depth, alias,
   and list-size bounds limit work before resolver execution. Expected input
   errors remain useful to clients, while unexpected implementation details
   are hidden behind a stable `Unexpected error.` message.
