-- 02_performance_indexes.sql
-- Extra indexes for the filters the coordinator pages use most.
-- Django already indexes foreign keys; these cover status filters and sorting.
-- Safe to run more than once. Not needed for a small demo, but cheap insurance
-- once real student numbers arrive.

CREATE INDEX IF NOT EXISTS idx_application_status_applied
  ON tracker_application (status, applied_at DESC);

CREATE INDEX IF NOT EXISTS idx_application_opportunity_status
  ON tracker_application (opportunity_id, status);

CREATE INDEX IF NOT EXISTS idx_opportunity_status_closes
  ON tracker_opportunity (status, closes_at);

CREATE INDEX IF NOT EXISTS idx_placement_status
  ON tracker_placement (status);

CREATE INDEX IF NOT EXISTS idx_progressreport_status_submitted
  ON tracker_progressreport (status, submitted_at DESC);

CREATE INDEX IF NOT EXISTS idx_student_verification_status
  ON tracker_student (verification_status);

-- Unread notifications only (small, fast index).
CREATE INDEX IF NOT EXISTS idx_notification_unread
  ON tracker_notification (recipient_id, created_at DESC)
  WHERE read_at IS NULL;

-- Supports the "3 requests in 7 days" limit check.
CREATE INDEX IF NOT EXISTS idx_internshiprequest_student_created
  ON tracker_internshiprequest (student_id, created_at DESC);
