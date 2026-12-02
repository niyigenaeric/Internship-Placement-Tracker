# Internship Placement Tracker

Django application using PostgreSQL, Django authentication/admin, and Bootstrap templates.

## Local setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set a generated `DJANGO_SECRET_KEY` and the connection values
from **Supabase Dashboard → your project → Connect → Session pooler**. Copy the
host and username exactly as shown. Supabase's default database name is
`postgres`, and the session pooler uses port `5432`; set `DB_SSLMODE=require`.
Do not use a Supabase publishable or service-role key here. Django connects
directly to PostgreSQL using the database password, which must stay server-side
in the ignored `.env` file.

With `DJANGO_DEBUG=False`, Django enforces HTTPS redirects, HSTS, and secure
session/CSRF cookies. In production, configure the hosting proxy to preserve
the original HTTPS scheme so Django recognizes secure requests.

Generate a secret key with:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Then initialize the database and create an administrator:

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/` to be routed to the dashboard for your account,
or `http://127.0.0.1:8000/admin/` for Django admin. The student portal is at
`http://127.0.0.1:8000/student/`; coordinator sign-in and the coordinator
portal are at `/coordinator/login/` and `/coordinator/`. Superuser sign-in and
the system dashboard are at `/admin-portal/login/` and `/admin-dashboard/`.
New accounts receive the student role by default; public signup cannot create
coordinator accounts. Signup collects the school, student number, program/class,
and cohort/year. New manual and Google signups remain pending while they can view
their dashboard; student features unlock after coordinator approval. Approval
assigns a unique system login code and sends it to the student's in-app
notifications. Students can sign in with either their email or system code
and their existing password. New notifications appear in a five-minute popup;
students can dismiss it to open the notification panel. Notification history
is available from the dashboard bell, where students can mark individual or
all notifications as read.
Action confirmations and errors use the same dismissible status popup across
student, recruiter, coordinator, and admin portal pages.

Coordinators can add and edit organizations and internship opportunities from
their portal. Recruiters can also submit and edit internship listings for their
own organizations; the organization is taken from the recruiter's logged-in
account, not selected on the listing form. New listings and changes remain
pending until a coordinator approves them. Coordinators can reject a submission
with a reason or close a published listing. Closing dates use Kigali local time;
after a deadline, listings stop appearing to students and are marked closed when
the marketplace or management pages are next accessed. Set the number of slots
on each internship. Verified
students can browse open opportunities and submit one application per
opportunity. Applications retain the student's account details and typed cover
letter, and can include a cover-letter file plus an optional recommendation
letter (PDF, DOC, or DOCX, up to 10 MB each). These files are attached to the
specific internship application and downloadable only by the student, a
coordinator, or a recruiter linked to that internship's organization.
Recruiters must include a rejection reason or acceptance letter and offer
details when making a final decision. They may also attach a signed decision
letter (PDF, DOC, or DOCX, up to 10 MB); applicants are notified in-app and can
read the decision or download the attachment from **My Applications**.
Coordinators can hide published listings from students or delete listings with
no student activity; listings with applications or questions must be hidden
instead to preserve their history. Hidden listings can be unhidden from the
coordinator panel, and hide/delete actions ask for confirmation. Recruiters can
edit a closed listing to propose a future deadline; changes to published
listings return to coordinator review. Recruiters can also archive positions to
stop new applications while preserving existing applications and review history,
then restore them to their active list.

Recruiters can self-register immediately with their contact name, email,
company name, and company address. Signup creates the organization and its
recruiter account together, then automatically generates a company-branded
organization login code. Recruiters can sign in with that code or their email
and password. Coordinators can view the organization details, linked account
names/emails, and login code in **Organizations**, while recruiters can find
their saved code in **Settings**. Passwords are never displayed to
coordinators. Recruiter data is scoped to their organizations' internships,
applicants, questions, and requests. Recruiters can answer student questions
about listings; question-and-answer text is visible to students without
revealing the questioner's identity. Verified students can also request an
internship from a recruiter organization, up to three requests in a rolling
seven-day period. Requests and replies reject email addresses and phone
numbers. A recruiter can decline a request or invite the student to an open
listing, which creates a normal application. Recruiters can shortlist, accept,
or reject candidates, and must provide a reason when rejecting. Acceptances
create placement records and cannot exceed the internship slot limit. Filling
the final slot closes the listing. Students receive an in-app notification
when a recruiter changes their application status, answers a question, or
responds to an internship request. Recruiters can enter placement dates and
status while accepting an applicant or update them later from Applicants;
coordinators can also manage placements. Students can submit progress reports
after a placement is marked active, and coordinators can review those reports.

Coordinator and student portals have separate dashboards, navigation, and
access checks. Superusers land on a system administration console with account
and role controls, organization access management, program-wide workload
counts, and links to the underlying records and operational review queues.
Superusers retain full coordinator access; coordinator accounts cannot
administer users or roles. Coordinator roles can be assigned by a trusted
superuser. Student details must be checked against an official roster or the
institution before approval; submitted details alone are not proof of
identity. The coordinator workspace links to the student directory and
approval queue, partner organizations, internship opportunities, applications,
placements, progress reviews, live reports and workflow guidance.

After updating an existing database, run `python manage.py migrate`. Existing
verified students receive a system login code in their in-app notifications;
pending students receive a code only after coordinator approval.

If PostgreSQL is not available yet, set `DB_ENGINE=sqlite` in `.env` for a
local-only test database. Set it back to `postgresql` before using Supabase.

## Google sign-up and sign-in

Google OAuth is provided by django-allauth. To enable it locally:

1. In Google Cloud Console, configure the OAuth consent screen and create an
   OAuth client ID for a **Web application**.
2. Add `http://127.0.0.1:8000` as an authorized JavaScript origin and
   `http://127.0.0.1:8000/accounts/google/login/callback/` as an authorized
   redirect URI.
3. Put the client ID and secret in the local `.env` file:

   ```dotenv
   GOOGLE_OAUTH_CLIENT_ID=your-client-id
   GOOGLE_OAUTH_CLIENT_SECRET=your-client-secret
   ```

4. Install dependencies if needed, run `python manage.py migrate`, and restart
   the development server.

Keep the client secret private and never commit `.env`. For a deployed site,
register its HTTPS origin and callback URL in Google Cloud and configure the
same environment variables in the hosting provider. Google signups must also
submit school and student details, then remain pending until coordinator
approval; Google authentication alone does not verify student status.

## Current scope

The project includes student registration and verification, student settings
for school details, optional school-change evidence uploads, coordinator
management of organizations, internship listing approvals, applications,
placements, and progress reports, recruiter-created listings and applicant
review, public listing questions and answers, student internship requests,
student browsing and applications, and a student Home page listing all
currently open, unfilled internships. The project also includes live
coordinator analytics and workflow guidance and a separate superuser dashboard.
Uploaded school-change evidence
is downloadable only by its owner and coordinators through an authenticated,
permission-checked view.

The shared interface uses a navy-and-teal palette with warmer focus accents
and larger text across public, student, recruiter, coordinator, and admin
screens.

## Coordinator workspace additions

* **Search, filters and pagination** on Applications and the Student directory
  (20 per page). Filters carry across pages. Press `/` to jump to the search box.
* **Application status history** is shown on each application so decisions can
  be audited.
* **CSV downloads** for applications, placements and students from Reports &
  analytics (and from the list pages). Cells that start with `=`, `+`, `-` or
  `@` are neutralised so spreadsheets cannot run them as formulas. Exports
  contain personal data; handle them under your school's data-protection rules.
* **Charts** on Reports & analytics, drawn in the browser from
  `/coordinator/api/chart-data/` with plain JavaScript (no external libraries).
* **Live sidebar badges** refresh every minute from
  `/coordinator/api/live-counts/`. The badge counts now appear on every
  coordinator page, not only on the dashboard.

New code: `tracker/coordinator_helpers.py`, `tracker/coordinator_tools.py`,
`static/js/coordinator-live.js`, `static/js/coordinator-charts.js`. Tests are in
`tracker/tests_coordinator_tools.py`.

## SQL scripts for Supabase

See `sql/README.md`. Run `01_lock_down_public_api.sql` before going live so the
public Supabase REST API cannot read your tables.

## One-command setup (Windows)

```powershell
.\scripts\setup.ps1 -UseSqlite
```

Tests always run on a temporary SQLite database, never on your Supabase data.
With `-UseSqlite`, the setup script first migrates the local `db.sqlite3` file
for development; back it up first if it contains data you need.

## Deploying to Vercel

Vercel detects Django from `manage.py` and the `WSGI_APPLICATION` setting, so no
`vercel.json` is required. Before deploying:

1. Push the project to GitHub and import it in Vercel.
2. Add every variable from `.env` in **Vercel > Settings > Environment
   Variables** (never commit `.env`). Use `DJANGO_DEBUG=False`.
3. Add your Vercel address to the Google OAuth **Authorized redirect URIs**:
   `https://YOUR-APP.vercel.app/accounts/google/login/callback/`
4. Uploads need object storage because Vercel's disk is temporary: create a
   private Supabase Storage bucket and set the `SUPABASE_S3_*` variables.
5. Run `python manage.py migrate` against the Supabase database, then run
   `sql/01_lock_down_public_api.sql`.

`settings.py` now trusts the `*.vercel.app` host, sets the proxy HTTPS header
(without it the HTTPS redirect loops), serves static files with WhiteNoise, and
reads email and storage settings from the environment.
