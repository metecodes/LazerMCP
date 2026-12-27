-- DESTRUCTIVE once scheduled: deletes design history 30 days after its last change.
-- lasermcp_projects also holds the user accounts (id 'account:<uid>', persist/accounts.py).
-- Those rows must never be deleted here: both conditions below keep them out.
-- Preview what the first run would delete:
--   SELECT count(*) FROM public.lasermcp_projects WHERE id NOT LIKE 'account:%'
--     AND jsonb_typeof(payload->'versions') = 'array'
--     AND coalesce(payload->>'updated', payload->>'created') < to_char((now() - interval '30 days') AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS');
BEGIN;
CREATE EXTENSION IF NOT EXISTS pg_cron WITH SCHEMA pg_catalog;
CREATE OR REPLACE FUNCTION public.lasermcp_cleanup_projects()
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE deleted integer;
BEGIN
  -- Timestamps are ISO 8601 UTC text, so text order is time order. A row without one is kept.
  WITH gone AS (
    DELETE FROM public.lasermcp_projects
    WHERE id NOT LIKE 'account:%'
      AND jsonb_typeof(payload->'versions') = 'array'
      AND coalesce(payload->>'updated', payload->>'created')
          < to_char((now() - interval '30 days') AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS')
    RETURNING id
  ),
  -- Files of a deleted project go with it (0009): the 15-minute artifact cleanup removes them.
  files AS (
    UPDATE public.lasermcp_artifacts SET expires_at = now()
    WHERE project_id IN (SELECT id FROM gone) RETURNING 1
  )
  SELECT count(*) INTO deleted FROM gone;

  RETURN deleted;
END;
$$;
REVOKE ALL ON FUNCTION public.lasermcp_cleanup_projects() FROM PUBLIC, anon, authenticated, service_role;
SELECT cron.schedule('lasermcp-project-cleanup', '17 3 * * *', 'SELECT public.lasermcp_cleanup_projects();');
COMMIT;
