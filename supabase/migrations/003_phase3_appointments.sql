-- Phase 3: 自主賞屋 3D 前台預約資料表
CREATE TABLE IF NOT EXISTS public.viewer_appointments (
  id BIGSERIAL PRIMARY KEY,
  case_key TEXT NOT NULL,
  case_name TEXT,
  visitor_name TEXT NOT NULL,
  phone TEXT NOT NULL,
  visit_type TEXT DEFAULT 'first',
  preferred_time TEXT,
  preferred_unit TEXT,
  notes TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_viewer_appointments_case_key ON public.viewer_appointments (case_key);
CREATE INDEX IF NOT EXISTS idx_viewer_appointments_created_at ON public.viewer_appointments (created_at DESC);

ALTER TABLE public.viewer_appointments ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public' AND tablename = 'viewer_appointments' AND policyname = 'viewer_appointments_public_all'
  ) THEN
    CREATE POLICY viewer_appointments_public_all
      ON public.viewer_appointments
      FOR ALL
      USING (true)
      WITH CHECK (true);
  END IF;
END $$;
