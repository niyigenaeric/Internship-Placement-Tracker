# SQL scripts (Supabase / PostgreSQL)

Run these in **Supabase Dashboard > SQL Editor**, after `python manage.py migrate`.

| File | Purpose | When |
|---|---|---|
| `01_lock_down_public_api.sql` | Turns on Row Level Security so the public Supabase REST API cannot read your tables. **Do this before going live.** | Once, and again after new tables are added |
| `02_performance_indexes.sql` | Extra indexes for status filters and sorting. | Optional |
| `03_reporting_views.sql` | Read-only reporting views in a private `reporting` schema. | Optional |

Django itself is not affected: it connects as the table owner, which bypasses
Row Level Security. After running script 01, open the site and sign in once to
confirm everything still loads.

Script 01 changes access for every table in the `public` schema. Review it
before running if another service depends on Supabase's REST API. The reporting
views are not granted to `anon`, `authenticated`, or `PUBLIC`; this package
doesn't create a BI user or grant access to one. If BI access is needed, have a
database administrator create a dedicated read-only role and grant it access
only to the `reporting` schema and required views.

Table names assume the Django app label `tracker`. If you rename the app,
update the table names in the scripts.
