-- ============================================================================
-- Lectra Migration 001: Parent Mobile (+91) & Fast2SMS Absence Notifications
-- Safe & idempotent: works with both modern (classes/class_students) and
-- legacy (subjects/subject_students) Supabase schemas, and cleans up any old
-- WhatsApp columns/tables if upgrading.
-- Run this in Supabase Dashboard -> SQL Editor.
-- ============================================================================

-- 1. Add Parent/Guardian Indian Mobile (+91) & SMS consent columns to students
ALTER TABLE public.students
  ADD COLUMN IF NOT EXISTS parent_mobile TEXT,
  ADD COLUMN IF NOT EXISTS sms_consent BOOLEAN NOT NULL DEFAULT TRUE;

-- If upgrading from the earlier WhatsApp schema, migrate existing numbers and drop old columns
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public' AND table_name = 'students' AND column_name = 'parent_whatsapp'
  ) THEN
    UPDATE public.students
    SET parent_mobile = COALESCE(parent_mobile, parent_whatsapp)
    WHERE parent_whatsapp IS NOT NULL;
    ALTER TABLE public.students DROP COLUMN IF EXISTS parent_whatsapp;
  END IF;

  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public' AND table_name = 'students' AND column_name = 'whatsapp_consent'
  ) THEN
    UPDATE public.students
    SET sms_consent = COALESCE(whatsapp_consent, TRUE);
    ALTER TABLE public.students DROP COLUMN IF EXISTS whatsapp_consent;
  END IF;
END $$;

DROP TABLE IF EXISTS public.notification_logs;

CREATE INDEX IF NOT EXISTS idx_students_parent_mobile
  ON public.students (parent_mobile)
  WHERE parent_mobile IS NOT NULL;

-- 2. Create sms_notification_logs table for delivery history, provider response & dedup
CREATE TABLE IF NOT EXISTS public.sms_notification_logs (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  student_id BIGINT NOT NULL REFERENCES public.students(student_id) ON DELETE CASCADE,
  class_id BIGINT,
  subject_id BIGINT,
  teacher_id BIGINT REFERENCES public.teachers(teacher_id) ON DELETE SET NULL,
  attendance_session_id TEXT NOT NULL,
  attendance_date DATE NOT NULL,
  dedup_key TEXT NOT NULL,
  recipient_mobile TEXT,
  sender_id TEXT,
  route TEXT,
  message_text TEXT,
  message_status TEXT NOT NULL CHECK (message_status IN ('pending', 'sent', 'failed', 'skipped')),
  provider_request_id TEXT,
  provider_response JSONB,
  error_message TEXT,
  retry_count INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes for fast notification history & deduplication checks
CREATE INDEX IF NOT EXISTS idx_sms_logs_teacher_created
  ON public.sms_notification_logs (teacher_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_sms_logs_session
  ON public.sms_notification_logs (attendance_session_id);

CREATE INDEX IF NOT EXISTS idx_sms_logs_student
  ON public.sms_notification_logs (student_id, attendance_date DESC);

-- Prevent duplicate SMS for the same student & attendance session once sent
CREATE UNIQUE INDEX IF NOT EXISTS uniq_sms_sent_session_dedup
  ON public.sms_notification_logs (dedup_key)
  WHERE message_status = 'sent';

-- 3. Grant permissions and configure Row Level Security (RLS)
GRANT SELECT, INSERT, UPDATE, DELETE ON public.sms_notification_logs TO anon, authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.sms_notification_logs_id_seq TO anon, authenticated;

ALTER TABLE public.sms_notification_logs ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'sms_notification_logs'
      AND policyname = 'Allow app access to sms_notification_logs'
  ) THEN
    CREATE POLICY "Allow app access to sms_notification_logs"
      ON public.sms_notification_logs
      FOR ALL
      USING (true)
      WITH CHECK (true);
  END IF;
END $$;
