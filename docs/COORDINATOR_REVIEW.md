# Coordinator portal review

Reviewed from the source zip: 67 files, about 1,950 lines of views, 1,620 lines
of tests, and one CSS file. The portal is already well built, with separate
student, recruiter, coordinator and admin areas, permission checks on every
view, a status audit trail, slot limits and in-app notifications.

## What a real coordinator interface needs, and where you stood

| Need | Before | Now |
|---|---|---|
| Approve students, listings, applications, placements, reports | Yes | Yes |
| Find one record quickly (search, status filter) | No | Applications and Student directory |
| Handle hundreds of records (pagination) | No, every row loaded at once | 20 per page on 4 lists |
| Audit who changed an application and when | Stored, not visible to the coordinator | Visible on each application |
| Reports the school office can open in Excel | No (numbers only) | CSV for applications, placements, students |
| Visual summary of the pipeline | No | 5 charts on Reports & analytics |
| Work-queue badges on every page | Only on 2 pages (bug) | Every coordinator page, refreshed each minute |
| Works when deployed on Vercel | Several blockers (below) | Fixed in settings; storage needs setup |
| Database not readable through Supabase's public API | Not addressed | `sql/01_lock_down_public_api.sql` |

## Problems found in the original

1. **Sidebar badges were inconsistent.** `pending_*_count` values were passed
   by only some views, so the badges vanished on Applications, Placements and
   other pages.
2. **No pagination anywhere.** Every list loaded all rows.
3. **Deployment blockers on Vercel:**
   * `SECURE_SSL_REDIRECT=True` without `SECURE_PROXY_SSL_HEADER` causes an
     endless redirect loop behind Vercel's proxy.
   * No `STATIC_ROOT` or static-file server, so CSS and JavaScript would not load.
   * No `CSRF_TRUSTED_ORIGINS`, so form posts fail on the live domain.
   * `*.vercel.app` was not in `ALLOWED_HOSTS`.
   * Uploads (school-change evidence) go to `media/` on a disk that is wiped
     between requests.
   * No email settings, so password reset would fail.
4. **Supabase exposes `public` tables over REST by default.** Nothing blocked
   that.
5. **No JavaScript beyond small inline scripts**, so no live behaviour.

## What was added

| Language | Files |
|---|---|
| Python | `tracker/coordinator_helpers.py`, `tracker/coordinator_tools.py`, changes to `views.py`, `context_processors.py`, `config/settings.py`, `config/urls.py`, tests in `tracker/tests_coordinator_tools.py` |
| JavaScript | `static/js/coordinator-live.js` (live badges, auto-apply filters, `/` shortcut), `static/js/coordinator-charts.js` (charts) |
| SQL | `sql/01_lock_down_public_api.sql`, `02_performance_indexes.sql`, `03_reporting_views.sql` |
| PowerShell | `scripts/setup.ps1` |
| HTML templates, CSS | pagination and filter partials, updated coordinator pages, new styles |

Recruiter invitations are now supported alongside self-registration. A
superuser creates a time-limited invite from Django Admin; the raw code is
displayed once, stored only as a hash, and consumed when the invitee activates
at `/recruiter/activate/`.

## Still recommended (not built)

* **Email notifications.** Settings are ready; the code that sends an email
  when a student is approved or an application changes is not written.
* **Bulk actions** (approve several students at once).
* **Coordinator notes** on a student or organization.
* **File storage**: install `django-storages[s3]` and set the `SUPABASE_S3_*`
  variables before real students upload documents.
* **Rate limiting on login** (for example django-axes).
* **A seed command** to create demo data for your presentation.
* **Accessibility pass** (colour contrast, keyboard order) and a mobile layout
  check of the sidebar.

## Verification status (please read)

* **Passed:** `python manage.py check`, `python manage.py makemigrations
  --check --dry-run`, JavaScript syntax checks, and PowerShell parsing.
* **Passed:** all 14 coordinator-tools tests and the pending-student dashboard
  regression test, using SQLite.
* **Full suite:** the initial run found 7 failures among 78 tests. The
  coordinator dashboard regression was fixed and its focused test now passes.
  The remaining known failures are unrelated existing portal login content and
  role handling, recruiter signup, and the student opportunity description
  preview. The full suite was not rerun after the dashboard fix.
* **Not run:** the setup script, SQL scripts against PostgreSQL, or a live
  Vercel deployment. SQL files were added only; none were executed.

With `-UseSqlite`, the setup script migrates the local `db.sqlite3`; back it up
first if it contains data you need. The test runner uses a separate temporary
SQLite test database.
