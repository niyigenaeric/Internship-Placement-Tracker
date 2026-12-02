-- 01_lock_down_public_api.sql
-- WHY: Supabase automatically exposes tables in the "public" schema through its
-- REST API. Anyone holding your public (anon) key could try to read them.
-- Django never uses that API; it connects directly as the database owner.
-- Turning on Row Level Security with NO policies makes the REST API return
-- nothing, while Django keeps working (table owners bypass RLS).
--
-- RUN: Supabase Dashboard > SQL Editor, after `python manage.py migrate`.
-- RE-RUN after any future migration that adds new tables.
-- DO NOT add FORCE ROW LEVEL SECURITY: that would also lock Django out.

DO $$
DECLARE
  t record;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
  END LOOP;
END $$;

-- Remove API privileges that Supabase grants by default.
REVOKE ALL ON ALL TABLES    IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES    FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;

-- CHECK: this should return zero rows.
SELECT tablename
FROM pg_tables
WHERE schemaname = 'public' AND NOT rowsecurity;
