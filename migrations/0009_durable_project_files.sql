-- Saved project files are kept as long as their project version; temporary files keep 24 hours.
-- Replaces the 0003 trigger that forced a 24-hour expiry on every artifact.
-- tmp/ paths: expires_at = created_at + 24 hours (always, the server cannot extend them).
-- artifacts/ paths: no expiry on insert. An update may set an expiry (e.g. when the project
-- is deleted), and the 15-minute cleanup then removes bytes and row as before.
-- Not destructive: no row is deleted or shortened by this migration.
BEGIN;
CREATE OR REPLACE FUNCTION public.lasermcp_set_artifact_expiry()
RETURNS trigger LANGUAGE plpgsql SET search_path = public AS $$
BEGIN
  IF TG_OP = 'UPDATE' THEN NEW.created_at := OLD.created_at; END IF;
  IF NEW.storage_path LIKE 'tmp/%' THEN
    NEW.expires_at := NEW.created_at + interval '24 hours';
  ELSIF TG_OP = 'INSERT' THEN
    NEW.expires_at := NULL;
  END IF;
  RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION public.lasermcp_set_artifact_expiry() FROM PUBLIC, anon, authenticated;
CREATE INDEX IF NOT EXISTS lasermcp_artifacts_project_idx ON public.lasermcp_artifacts (project_id);
NOTIFY pgrst, 'reload schema';
COMMIT;
