-- more_students.sql — adds students 4-20 and two enrollments each.
-- Run ONCE after seed.sql.  Running twice will violate the unique constraint.
--
-- Usage: psql -h localhost -U catalog_app -d course_catalog -f more_students.sql

INSERT INTO students (name, email) VALUES
  ('Student 04', 's04@example.com'),
  ('Student 05', 's05@example.com'),
  ('Student 06', 's06@example.com'),
  ('Student 07', 's07@example.com'),
  ('Student 08', 's08@example.com'),
  ('Student 09', 's09@example.com'),
  ('Student 10', 's10@example.com'),
  ('Student 11', 's11@example.com'),
  ('Student 12', 's12@example.com'),
  ('Student 13', 's13@example.com'),
  ('Student 14', 's14@example.com'),
  ('Student 15', 's15@example.com'),
  ('Student 16', 's16@example.com'),
  ('Student 17', 's17@example.com'),
  ('Student 18', 's18@example.com'),
  ('Student 19', 's19@example.com'),
  ('Student 20', 's20@example.com');

-- Each new student gets two enrollments: one in modern-frontend, one in backend-fastapi.
INSERT INTO enrollments (course_id, student_id)
SELECT c.cid, s.id
FROM   (VALUES ('modern-frontend'), ('backend-fastapi')) AS c(cid)
CROSS  JOIN students s
WHERE  s.email LIKE 's__@example.com'
ON CONFLICT DO NOTHING;
