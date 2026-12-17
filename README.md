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

For recruiter accounts tied to an existing organization, a superuser can create
a time-limited invitation from **Admin > Recruiter invitations**. The generated
one-time code is shown only after saving; share it securely with the invitee,
who can activate at `/recruiter/activate/`. Activation creates a recruiter
account and organization membership, consumes the invitation, and lets the
recruiter sign in with their email or the organization's login code. Public
recruiter self-signup remains available.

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

## Split deployment: Vercel frontend, Render backend, Supabase

The target layout is a Vite/React frontend on Vercel, the Django app/API on
Render, and PostgreSQL plus private file storage on Supabase. The frontend is
being migrated in stages. The existing Django templates remain available on
Render and are not replaced until the SPA reaches feature parity. The SPA now
includes the student and recruiter workflows. Recruiters can manage listings,
review applicants and placements, answer student questions, respond to
internship requests, and view organization settings. Public signup, Google
OAuth, coordinator, and admin workflows still use Django templates.

Use custom domains under the same parent domain for the frontend and API, such
as `app.example.com` and `api.example.com`. This lets the browser send the
Django session cookie as a same-site credential. Default `vercel.app` and
`onrender.com` domains are cross-site and may be blocked by browser third-party
cookie policies.

### Prepare Supabase

1. Create a PostgreSQL project. Copy the **Session pooler** values from
   **Connect** and use `DB_SSLMODE=require`.
2. Create a **private** Storage bucket for application documents.
3. Copy the bucket's S3 endpoint, access key, secret key, and region from
   **Storage > S3 connection details**. Do not use a Supabase publishable or
   service-role API key as an S3 credential.
4. After migrations have created the Django tables, run
   `sql/01_lock_down_public_api.sql` in the Supabase SQL editor.

### Deploy the Django backend to Render

1. Push the repository to GitHub and create a Render Blueprint from the
   repository. Render reads [render.yaml](render.yaml) and builds the backend
   image from [Dockerfile](Dockerfile). The image installs Python
   dependencies, collects static files, and starts Gunicorn through
   [docker-entrypoint.sh](docker-entrypoint.sh), binding to Render's `PORT`.
2. Configure the `sync: false` variables in the Render dashboard:

   ```dotenv
   DB_USER=<session-pooler-username-from-supabase>
   DB_PASSWORD=<supabase-database-password>
   DB_HOST=<session-pooler-host-from-supabase>
   SUPABASE_S3_BUCKET=<private-bucket-name>
   SUPABASE_S3_ENDPOINT=<S3-endpoint-from-supabase>
   SUPABASE_S3_ACCESS_KEY=<S3-access-key>
   SUPABASE_S3_SECRET_KEY=<S3-secret-key>
   SUPABASE_S3_REGION=<S3-region-from-supabase>
   DJANGO_ALLOWED_HOSTS=api.example.com
   DJANGO_CSRF_TRUSTED_ORIGINS=https://app.example.com,https://api.example.com
   CORS_ALLOWED_ORIGINS=https://app.example.com
   SESSION_COOKIE_DOMAIN=.example.com
   CSRF_COOKIE_DOMAIN=.example.com
   ```

   Render generates `DJANGO_SECRET_KEY`; the Blueprint sets production mode
   and PostgreSQL defaults. Never commit production credentials. Leave both
   cookie `SAMESITE` settings at `Lax` for sibling custom domains. If you use
   the provider domains instead, setting both to `None` is required but does
   not avoid browser third-party-cookie restrictions.
3. Add `api.example.com` as a custom domain to Render and configure its DNS.
   The Render hostname is added to Django's allowed hosts automatically.
4. Open the Render service Shell and run `python manage.py migrate` once, then
   create the initial administrator with `python manage.py createsuperuser`.
   Do not run migrations automatically at container startup. Take a database
   backup before subsequent production migrations.
5. If Google sign-in remains in use during migration, configure the OAuth
   callback as `https://api.example.com/accounts/google/login/callback/` and
   set `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET` on Render.

### Deploy the SPA to Vercel

1. Import the same GitHub repository as a Vercel project and set its **Root
   Directory** to `frontend`. Vercel installs dependencies from
   `frontend/package.json`, runs `npm run build`, and serves `dist`;
   [frontend/vercel.json](frontend/vercel.json) enables SPA route fallback.
   The `/api/*` rewrite proxies browser API requests to the Render service so
   session cookies stay on the Vercel origin.
   The frontend keeps its theme stylesheet and logo inside `frontend`, so the
   Vercel build does not depend on files outside its project root. Keep
   `frontend/src/tracker-theme.css` synchronized with Django's
   `static/css/tracker.css` when changing the shared portal design.
2. The production legacy portal URL defaults to the Render service URL. Set
   `VITE_API_BASE_URL` only when intentionally bypassing the Vercel API proxy,
   and set `VITE_LEGACY_APP_URL` only when using a custom backend domain. Add
   preview deployment origins to Render's `DJANGO_CSRF_TRUSTED_ORIGINS` if
   previews should use the production API. CORS origins are not needed for API
   calls routed through the Vercel proxy.
3. Add `app.example.com` as a Vercel custom domain and configure its DNS.
   Keep allowed CORS origins narrow; do not use `*` with session cookies.

The API exposes `/api/health/`, `/api/auth/csrf/`, `/api/auth/login/`,
`/api/auth/logout/`, `/api/auth/me/`, and student endpoints under
`/api/student/` for the dashboard, opportunities, applications, placements,
reports, settings, notifications, internship requests, and questions. The
existing `/api/me/` and read endpoints retain their previous behavior. Session
authentication uses Django's CSRF protection and cross-origin credentials.
Public signup and Google OAuth, plus recruiter, coordinator, and admin features,
still use Django templates on Render.

For local development, run Django on port 8000 and use `npm run dev` from
`frontend`; Vite proxies `/api` to Django. See
[frontend/.env.example](frontend/.env.example) for the production API URL.
Configure `EMAIL_*` on Render for password resets and outbound email.

The root [Dockerfile](Dockerfile) packages the Django backend only; the
frontend remains an independent Vercel deployment. To run the backend
container locally with values from `.env`:

```powershell
docker build -t internship-placement-tracker-api .
docker run --rm --env-file .env internship-placement-tracker-api python manage.py migrate
docker run --rm --env-file .env -p 8000:10000 internship-placement-tracker-api
```

The entrypoint passes management commands through to Django and binds Gunicorn
to `PORT` (default `10000`). [.dockerignore](.dockerignore) keeps local
environment files, virtual environments, databases, uploads, and frontend
dependencies out of the backend image.

## Legacy deployment: Django hosted on Vercel (not current setup)

The following instructions apply only if you choose to host the entire Django
application on Vercel instead of the split Render/Vercel deployment above.

Vercel detects this Django project from `manage.py` and `WSGI_APPLICATION`.
No custom `vercel.json`, start command, or `collectstatic` build command is
needed. Vercel builds and serves static assets from the CDN. Django still needs
external persistent services for the database and uploaded documents.

### Choose plans

* **Demo or evaluation:** Vercel Hobby ($0) plus Supabase Free ($0) can be used
  to try the deployment, subject to each provider's current usage limits.
  Supabase Free projects may pause after 7 days of inactivity and include
  limited database and file storage, so this is not a dependable always-on
  production setup.
* **Real school or organization use:** use a paid database plan so the project
  does not pause and has production backup/support options. At the time this
  section was updated, Supabase Pro starts at $25/month and Vercel Pro at
  $20/month; verify current pricing and usage billing before subscribing.
  Vercel Hobby has monthly usage limits and may pause deployments that exceed
  them. These prices exclude taxes and any overages or add-ons.

### Prepare Supabase

1. Create a PostgreSQL project and copy the **Session pooler** connection
   values from **Connect**. Use `DB_SSLMODE=require`.
2. In **Storage**, create a **private** bucket for application documents.
3. Open the Storage S3 connection details and copy its endpoint, access key,
   secret key, and region. Do not use a Supabase publishable or service-role
   API key as an S3 credential.
4. After the database is initialized, run `sql/01_lock_down_public_api.sql`
   from the Supabase SQL editor.

### Deploy from GitHub

1. Push the project to GitHub, import the repository in Vercel, and deploy
   using the detected Django settings. The default production branch is `main`.
2. In **Vercel > Project > Settings > Environment Variables**, set the
   following for **Production** (and Preview too, if preview deployments need
   to connect to a separate test database and bucket):

   ```dotenv
   DJANGO_SECRET_KEY=<generated-long-random-secret>
   DJANGO_DEBUG=False
   DB_ENGINE=postgresql
   DB_NAME=postgres
   DB_USER=<session-pooler-username-from-supabase>
   DB_PASSWORD=<supabase-database-password>
   DB_HOST=<session-pooler-host-from-supabase>
   DB_PORT=5432
   DB_SSLMODE=require
   DB_CONNECT_TIMEOUT=15
   SUPABASE_S3_BUCKET=<private-bucket-name>
   SUPABASE_S3_ENDPOINT=<S3-endpoint-from-supabase>
   SUPABASE_S3_ACCESS_KEY=<S3-access-key>
   SUPABASE_S3_SECRET_KEY=<S3-secret-key>
   SUPABASE_S3_REGION=<S3-region-from-supabase>
   ```

   Generate the Django secret locally with
   `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`.
   Do not add production secrets to Git. `VERCEL_URL` and the standard
   `*.vercel.app` host/CSRF settings are detected automatically. For a custom
   domain, also set `DJANGO_ALLOWED_HOSTS` to include the domain and
   `DJANGO_CSRF_TRUSTED_ORIGINS=https://your-domain.example`.
3. If Google sign-in is enabled, set `GOOGLE_OAUTH_CLIENT_ID` and
   `GOOGLE_OAUTH_CLIENT_SECRET`. Add
   `https://YOUR-APP.vercel.app/accounts/google/login/callback/` to the Google
   OAuth client's authorized redirect URIs.
4. Run production migrations once after configuring the environment and
   before accepting traffic. With the Vercel CLI installed and the project
   linked, pull Production variables locally and migrate:

   ```powershell
   vercel env pull .env.local --environment=production
   python manage.py migrate
   python manage.py createsuperuser
   ```

   `.env.local` is ignored by Git and loaded by Django settings. These commands
   change the production database; back it up before future migrations. Do not
   run migrations as part of every build or Preview deployment.

Vercel terminates HTTPS; the project recognizes its forwarded HTTPS header.
Production startup intentionally fails with a clear configuration error if
Vercel is missing its PostgreSQL or persistent file-storage settings. Email
delivery also needs an SMTP provider; configure the `EMAIL_*` variables for
password reset email and other outbound email features.
