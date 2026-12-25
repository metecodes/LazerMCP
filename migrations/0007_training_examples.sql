-- Designs kept only with the user's explicit consent. Server (service_role) access only.
BEGIN;
CREATE TABLE IF NOT EXISTS public.lasermcp_training_examples (
  id uuid PRIMARY KEY,
  created_at timestamptz NOT NULL DEFAULT now(),
  owner_hash text NOT NULL,
  consent_version text NOT NULL,
  source text NOT NULL DEFAULT 'unknown',
  prompt text NOT NULL DEFAULT '',
  request text NOT NULL DEFAULT '',
  thickness numeric NOT NULL DEFAULT 3,
  plan jsonb NOT NULL DEFAULT '{}'::jsonb,
  svg text,
  final_status text NOT NULL,
  production boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS lasermcp_training_owner_idx ON public.lasermcp_training_examples (owner_hash);
ALTER TABLE public.lasermcp_training_examples ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.lasermcp_training_examples FROM PUBLIC, anon, authenticated;
GRANT ALL ON public.lasermcp_training_examples TO service_role;
NOTIFY pgrst, 'reload schema';
COMMIT;
