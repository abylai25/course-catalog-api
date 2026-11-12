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

Create a local database role and database from a PostgreSQL administrator
account (choose a local password and put the matching URL in `.env`):

```sql
CREATE ROLE catalog_app LOGIN PASSWORD 'change-me';
CREATE DATABASE course_catalog OWNER catalog_app;
```

Set `DATABASE_URL` in the local `.env` to the PostgreSQL `course_catalog`
database. `GRAPHQL_INTROSPECTION` defaults to `true`; set it to `false` for
deployments where schema discovery should be disabled. Never commit `.env`.

To create a clean training database, connect as a PostgreSQL administrator:

```

To run the development API from `course-catalog-api`:

```powershell
fastapi dev main.py
```

The interactive REST documentation is at
[`http://localhost:8000/docs`](http://localhost:8000/docs); the GraphQL endpoint
is [`http://localhost:8000/graphql`](http://localhost:8000/graphql).sql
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

For a duplicate enrollment, the mutation returns a domain error in its
payload:

```json
{
  "data": {
    "enroll": {
      "enrollment": null,
      "userErrors": [
        {
          "code": "ALREADY_ENROLLED",
          "message": "Student is already enrolled in this course"
        }
      ]
    }
  }
}
```

## REST vs GraphQL comparison

Measurements are from `measure.py`, `try_n_plus_1.py`, and `TestClient`
responses on the seeded data plus `more_students.sql` (20 students and 40
enrollments). “SQL” is the `X-SQL-Queries` count; one HTTP round is one client
request/response exchange. The `measure.py` REST line reports the five SQL
requests across two HTTP rounds; the GraphQL line reports its one HTTP request
and three SQL statements.

| Scenario | REST HTTP requests / SQL | GraphQL HTTP requests / SQL | Result |
|---|---:|---:|---|
| Student 2 and their course details | 2 / 5 | 1 / 3 | GraphQL uses one HTTP request and two fewer SQL statements. |
| All 6 seeded enrollments with courses and students | 1 / 6 | 1 / 3 | GraphQL batches related course and student rows. |
| All 40 fixture enrollments with courses and students | 1 / 40 | 1 / 3 | DataLoader avoids 37 additional REST-style lookups. |
| List 20 students | 20 / 20 | 1 / 1 | GraphQL returns the collection in one request. |
| List courses | 1 / 1 | 1 / 1 | Both transports use one request and one SQL statement. |
| Get student 2 | 1 / 1 | 1 / 1 | Both are equivalent for a single resource. |
| Invalid list limit | 1 / 0 | 1 / 0 | Both APIs reject invalid input before executing SQL. |
| Twelve likes | 12 / 12 | 1 / 0 | GraphQL rejects more than ten aliases before any mutation executes. |

The measurements distinguish database statements from HTTP round trips:
GraphQL reduces round trips for nested data, while DataLoaders reduce its
database work from N+1 behavior to a fixed three statements. REST remains
simple for resource-oriented requests; the measured REST enrollment-details
endpoint issues one course lookup per enrollment, making its N+1 behavior
visible.

## Experiment log

Each experiment records the observation, its cause, and the resulting fix or
implementation.

1. **REST error handling.**
   - **Observation:** Duplicate email and duplicate enrollment returned 409;
     missing course and student returned 404; all four business errors used
     `application/problem+json`. A one-character name returned 422.
   - **Cause:** Database constraints are the final authority for uniqueness
     and foreign keys, while request validation should reject malformed input
     before SQL. Stable error types come from the domain error mapper.
   - **Fix:** Centralized business operations and constraint translation in
     `services.py`; `problem.py` maps `ServiceError` to RFC Problem Details,
     and Pydantic validates the minimum name length.
2. **GraphQL course queries.**
   - **Observation:** The course list returned six seeded courses, elective
     filtering returned two, an existing course returned its fields, and an
     unknown course resolved to `null`.
   - **Cause:** A GraphQL field resolver maps the requested shape to a
     SQLAlchemy query; optional arguments should narrow the query without
     changing the response shape.
   - **Fix:** Added the `Course` type and query resolvers, preserving a
     nullable single-course lookup and deterministic list ordering.
3. **Nested student/enrollment relationships.**
   - **Observation:** Queries for students with enrollments and enrollments
     with course and student data worked; before batching, relation lookups
     grew with the number of parent rows.
   - **Cause:** Resolving a relationship separately for each parent creates
     the N+1 query pattern.
   - **Fix:** Added Strawberry `Student` and `Enrollment` types with nested
     resolvers and request context for the database session. Step 6 replaced
     per-parent relationship lookups with request-scoped DataLoaders.
4. **GraphQL mutations.**
   - **Observation:** A duplicate enrollment produced `ALREADY_ENROLLED` in
     `userErrors`, while `likeCourse` incremented the counter and returned the
     updated course.
   - **Cause:** Domain errors are expected mutation outcomes, not GraphQL
     transport failures. A read/modify/write likes counter could lose
     concurrent updates.
   - **Fix:** Reused service-layer mutation functions; returned domain errors
     in payloads and used a single atomic SQL `UPDATE ... RETURNING` for likes.
5. **N+1 baseline.**
   - **Observation:** The pre-DataLoader experiment documented 7 SQL statements
     for each nested query with the three seeded students, growing to 27 for
     students → enrollments and 24 for enrollments → course/student with 20
     students.
   - **Cause:** Each nested resolver queried its relation independently;
     increasing parent rows increased database round trips.
   - **Fix:** Kept a repeatable `more_students.sql` fixture and a
     `TestClient`-based `try_n_plus_1.py` to compare the same query shapes
     before and after batching without starting a server.
6. **DataLoader batching.**
   - **Observation:** With 20 students and 40 enrollments, both nested query
     shapes returned complete results with exactly 3 SQL statements.
   - **Cause:** One root query fetches parent rows, then each needed relation
     can be fetched for all collected keys in a batch.
   - **Fix:** Implemented `batch_loader` using the mapped column key, grouped
     result rows by that key, and rebuilt the result list in the exact input
     key order. Four loaders are created per request for courses, students,
     and the two enrollment collections.
7. **GraphQL protections.**
   - **Observation:** Depth > 5, more than 10 aliases, limits outside 1–100,
     and malformed student IDs were rejected. Twelve aliased likes returned
     `12 aliases found. Allowed: 10` with `X-SQL-Queries: 0`. A forced internal
     exception was reported as `Unexpected error.`; introspection was disabled
     when configured off.
   - **Cause:** Unbounded query complexity and alias fan-out can multiply work;
     internal exception details should not be exposed to clients.
   - **Fix:** Added depth and alias limiters, explicit argument validators,
     error masking for internal exceptions, and the conditional
     `DisableIntrospection` extension.
8. **REST/GraphQL comparison and frontend pages.**
   - **Observation:** Fetching student 2 and their course details took 5 SQL
     statements over two REST exchanges; the equivalent nested GraphQL query
     took 3 SQL statements in one exchange. TypeScript validation passed for
     both comparison pages.
   - **Cause:** REST returns one resource shape per route, while GraphQL can
     fetch nested relationships together; DataLoaders batch those relationships.
   - **Fix:** Added the student REST routes and reusable enrollment-details
     query, `measure.py`, shared no-store API/GraphQL clients, and the
     `/my-courses-rest` and `/my-courses` Server Component pages.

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
