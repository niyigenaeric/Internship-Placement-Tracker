-- 03_reporting_views.sql
-- Read-only views for the school office and for presentations.
-- They live in a separate "reporting" schema that the Supabase REST API does
-- NOT expose, so the personal data inside them cannot leak through the API.
-- Query them from the Supabase SQL Editor, or connect a BI tool (for example
-- Metabase) using a read-only database user.

CREATE SCHEMA IF NOT EXISTS reporting;
REVOKE ALL ON SCHEMA reporting FROM PUBLIC, anon, authenticated;

-- One row per placement, with student and organization details.
CREATE OR REPLACE VIEW reporting.placement_report AS
SELECT
  p.id                                                         AS placement_id,
  btrim(coalesce(u.first_name, '') || ' ' || coalesce(u.last_name, '')) AS student_name,
  u.email                                                      AS student_email,
  s.student_number,
  s.school,
  s.program,
  s.cohort,
  org.name                                                     AS organization,
  o.title                                                      AS internship,
  p.start_date,
  p.end_date,
  p.status                                                     AS placement_status,
  a.applied_at
FROM tracker_placement   p
JOIN tracker_application a   ON a.id   = p.application_id
JOIN tracker_student     s   ON s.id   = a.student_id
JOIN tracker_profile     pr  ON pr.id  = s.profile_id
JOIN auth_user           u   ON u.id   = pr.user_id
JOIN tracker_opportunity o   ON o.id   = a.opportunity_id
JOIN tracker_organization org ON org.id = o.organization_id;

-- How busy each partner organization is.
CREATE OR REPLACE VIEW reporting.organization_summary AS
SELECT
  org.id,
  org.name,
  count(DISTINCT o.id)                                       AS internships,
  count(DISTINCT a.id)                                       AS applications,
  count(DISTINCT a.id) FILTER (WHERE a.status = 'accepted')  AS accepted
FROM tracker_organization org
LEFT JOIN tracker_opportunity o ON o.organization_id = org.id
LEFT JOIN tracker_application a ON a.opportunity_id  = o.id
GROUP BY org.id, org.name;

-- Slots used and remaining for every internship.
CREATE OR REPLACE VIEW reporting.slot_usage AS
SELECT
  o.id,
  org.name                                                   AS organization,
  o.title,
  o.status,
  o.slots,
  count(a.id) FILTER (WHERE a.status = 'accepted')           AS accepted,
  o.slots - count(a.id) FILTER (WHERE a.status = 'accepted') AS slots_left
FROM tracker_opportunity o
JOIN tracker_organization org ON org.id = o.organization_id
LEFT JOIN tracker_application a ON a.opportunity_id = o.id
GROUP BY o.id, org.name;

-- Example:
--   SELECT * FROM reporting.placement_report ORDER BY start_date;
--   SELECT * FROM reporting.slot_usage WHERE slots_left > 0;
