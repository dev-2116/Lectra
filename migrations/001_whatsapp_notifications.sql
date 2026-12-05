-- ============================================================================
-- Lectra Migration 001: Parent WhatsApp Numbers & Absence Notification Logs
-- Safe & idempotent: works with both modern (classes/class_students) and
-- legacy (subjects/subject_students) Supabase schemas.
-- Run this in Supabase Dashboard -> SQL Editor.
-- ============================================================================

-- 1. Add Parent/Guardian WhatsApp & consent columns to students
ALTER TABLE public.students
  ADD COLUMN IF NOT EXISTS parent_whatsapp TEXT,
  ADD COLUMN IF NOT EXISTS whatsapp_consent BOOLEAN NOT NULL DEFAULT TRUE;

-- Optional index for lookups by parent WhatsApp number
CREATE INDEX IF NOT EXISTS idx_students_parent_whatsapp
  ON public.students (parent_whatsapp)
  WHERE parent_whatsapp IS NOT NULL;

-- 2. Create notification_logs table to track delivery status & prevent duplicates
CREATE TABLE IF NOT EXISTS public.notification_logs (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  student_id BIGINT NOT NULL REFERENCES public.students(student_id) ON DELETE CASCADE,
  class_id BIGINT,
  subject_id BIGINT,
  teacher_id BIGINT REFERENCES public.teachers(teacher_id) ON DELETE SET NULL,
  session_id TEXT NOT NULL,
  attendance_date DATE NOT NULL,
  dedup_key TEXT NOT NULL,
  recipient_phone TEXT,
  template_name TEXT,
  message_preview TEXT,
  status TEXT NOT NULL CHECK (status IN ('pending', 'sent', 'failed', 'skipped')),
  wa_message_id TEXT,
  error_message TEXT,
  retry_count INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes for fast notification history & deduplication checks
CREATE INDEX IF NOT EXISTS idx_notification_logs_teacher_created
  ON public.notification_logs (teacher_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notification_logs_session
  ON public.notification_logs (session_id);

CREATE INDEX IF NOT EXISTS idx_notification_logs_dedup
  ON public.notification_logs (dedup_key, status);

-- Enforce at database level that at most one 'sent' notification exists per dedup_key
-- (student_id + class_id + attendance_date), preventing duplicate WhatsApp alerts.
CREATE UNIQUE INDEX IF NOT EXISTS uniq_notification_sent_dedup
  ON public.notification_logs (dedup_key)
  WHERE status = 'sent';

-- 3. Grant permissions and configure Row Level Security (RLS)
GRANT SELECT, INSERT, UPDATE, DELETE ON public.notification_logs TO anon, authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.notification_logs_id_seq TO anon, authenticated;

ALTER TABLE public.notification_logs ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'notification_logs'
      AND policyname = 'Allow app access to notification_logs'
  ) THEN
    CREATE POLICY "Allow app access to notification_logs"
      ON public.notification_logs
      FOR ALL
      USING (true)
      WITH CHECK (true);
  END IF;
END $$;
