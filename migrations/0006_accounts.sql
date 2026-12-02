-- Durable account review state. Serverless instances must not rely on users.json alone.
-- Namespaced like 0002: safe to apply to the shared Supabase project.

CREATE TABLE IF NOT EXISTS public.lasermcp_accounts (
  id text PRIMARY KEY,
  email text,
  name text,
  account_model text NOT NULL DEFAULT 'user',
  kind text NOT NULL DEFAULT 'individual',
  org_grant boolean NOT NULL DEFAULT false,
  approval_status text NOT NULL DEFAULT 'pending'
    CHECK (approval_status IN ('pending', 'approved', 'denied')),
  approval_requested_at timestamptz,
  trial_started_at timestamptz,
  trial_expires_at timestamptz,
  trial_approved_by text,
  approved_at timestamptz,
  approved_by text,
  membership_approved_at timestamptz,
  membership_approved_by text,
  denied_at timestamptz,
  denied_by text,
  org_granted_at timestamptz,
  org_granted_by text,
  model_set_at timestamptz,
  model_set_by text,
  last_seen timestamptz,
  created timestamptz NOT NULL DEFAULT now(),
  payload jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS lasermcp_accounts_email_idx
  ON public.lasermcp_accounts (lower(email));
CREATE INDEX IF NOT EXISTS lasermcp_accounts_approval_idx
  ON public.lasermcp_accounts (approval_status, approval_requested_at DESC);

ALTER TABLE public.lasermcp_accounts ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.lasermcp_accounts FROM PUBLIC, anon, authenticated;
GRANT ALL ON public.lasermcp_accounts TO service_role;
