"""
Comprehensive automated tests for Parent WhatsApp Number & Meta Cloud API
absence notifications + Streamlit UI integration.

Uses an isolated temporary SQLite database and mocks Meta Graph API HTTP calls
so tests are fast, deterministic, and leave production data untouched.
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import src.database.local_db as ldb
import src.database.db as db
import src.services.whatsapp_service as wa


class TestWhatsAppFeature(unittest.TestCase):
    def setUp(self):
        self._tmp_dir = tempfile.TemporaryDirectory()
        self._orig_db_path = ldb.DB_PATH
        self._orig_supabase = db.supabase
        ldb.DB_PATH = os.path.join(self._tmp_dir.name, "test_lectra.db")
        db.supabase = None  # Isolate DB tests against local SQLite cleanly
        ldb.init_db()

        self._orig_env = {
            k: os.environ.get(k)
            for k in (
                "WHATSAPP_ACCESS_TOKEN",
                "WHATSAPP_PHONE_NUMBER_ID",
                "WHATSAPP_TEMPLATE_NAME",
                "WHATSAPP_TEMPLATE_LANGUAGE",
                "WHATSAPP_API_VERSION",
                "WHATSAPP_ENABLED",
            )
        }
        os.environ["WHATSAPP_ACCESS_TOKEN"] = "test_secret_token_do_not_leak"
        os.environ["WHATSAPP_PHONE_NUMBER_ID"] = "123456789012345"
        os.environ["WHATSAPP_TEMPLATE_NAME"] = "student_absence_alert"
        os.environ["WHATSAPP_TEMPLATE_LANGUAGE"] = "en"
        os.environ["WHATSAPP_API_VERSION"] = "v21.0"
        os.environ["WHATSAPP_ENABLED"] = "true"

    def tearDown(self):
        ldb.DB_PATH = self._orig_db_path
        db.supabase = self._orig_supabase
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp_dir.cleanup()

    # ---------- 1. Phone validation & masking ----------

    def test_phone_validation_and_masking(self):
        valid_cases = [
            ("+919876543210", "+919876543210"),
            ("9876543210", "+919876543210"),
            ("09876543210", "+919876543210"),
            ("91 98765-43210", "+919876543210"),
            ("0014155552671", "+14155552671"),
            ("+1 (415) 555-2671", "+14155552671"),
        ]
        for raw, expected in valid_cases:
            ok, norm, err = wa.validate_and_normalize_whatsapp(raw)
            self.assertTrue(ok, f"Expected valid for {raw}, got err={err}")
            self.assertEqual(norm, expected)

        invalid_cases = ["", "   ", "12345", "abc9876543", "+919999999999", "5123456789"]
        for raw in invalid_cases:
            ok, norm, err = wa.validate_and_normalize_whatsapp(raw)
            self.assertFalse(ok, f"Expected invalid for {raw}")
            self.assertIsNone(norm)
            self.assertTrue(bool(err))

        self.assertEqual(wa.mask_phone_number("+919876543210"), "+91 ******3210")

    # ---------- 2. Student registration, update & authorization ----------

    def test_student_whatsapp_registration_and_authorized_update(self):
        t1 = db.create_teacher("t1@school.test", "Teacher One", "pass1")[0]["teacher_id"]
        t2 = db.create_teacher("t2@school.test", "Teacher Two", "pass2")[0]["teacher_id"]
        c1 = db.create_class("STD5A", "ધોરણ 5 — વર્ગ અ", t1)[0]["class_id"]

        stu, err = db.register_student_in_class(
            c1,
            "આયુષી પટેલ",
            "1",
            face_embedding={"model": "buffalo_l", "dim": 512, "embeddings": [[0.1] * 512]},
            parent_whatsapp="+919876543210",
            whatsapp_consent=True,
        )
        self.assertIsNone(err)
        self.assertIsNotNone(stu)

        enrolled = db.get_class_enrolled_students(c1)
        self.assertEqual(len(enrolled), 1)
        self.assertEqual(enrolled[0]["parent_whatsapp"], "+919876543210")
        self.assertTrue(enrolled[0]["whatsapp_consent"])

        # Unauthorized teacher t2 cannot edit t1's student
        denied = db.update_student_details(
            enrolled[0]["student_id"],
            name="Hacked",
            roll_no="1",
            class_id=c1,
            parent_whatsapp="+919111111111",
            teacher_id=t2,
        )
        self.assertFalse(denied)

        # Authorized teacher t1 can update parent WhatsApp and consent
        allowed = db.update_student_details(
            enrolled[0]["student_id"],
            name="આયુષી પટેલ",
            roll_no="1",
            class_id=c1,
            parent_whatsapp="+919811122233",
            whatsapp_consent=False,
            teacher_id=t1,
        )
        self.assertTrue(allowed)
        enrolled_after = db.get_class_enrolled_students(c1)
        self.assertEqual(enrolled_after[0]["parent_whatsapp"], "+919811122233")
        self.assertFalse(enrolled_after[0]["whatsapp_consent"])

    # ---------- 3. Absence-only dispatch, template payload & dedup ----------

    @patch("src.services.whatsapp_service.requests.post")
    def test_absence_only_notifications_and_deduplication(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"messages": [{"id": "wamid.HBgM919876543210"}]}
        mock_post.return_value = mock_resp

        t1 = db.create_teacher("t1@school.test", "Teacher One", "pass1")[0]["teacher_id"]
        c1 = db.create_class("STD5A", "ધોરણ 5 — વર્ગ અ", t1)[0]["class_id"]

        s_present, _ = db.register_student_in_class(c1, "Present Student", "1", None, "+919810112233", True)
        s_absent, _ = db.register_student_in_class(c1, "Absent Student", "2", None, "+919820445566", True)
        s_no_phone, _ = db.register_student_in_class(c1, "No Phone Student", "3", None, None, True)
        s_no_consent, _ = db.register_student_in_class(c1, "No Consent Student", "4", None, "+919830778899", False)

        enrolled = db.get_class_enrolled_students(c1)
        logs = [
            {"student_id": s_present["student_id"], "class_id": c1, "is_present": True, "timestamp": "2026-12-05T14:00:00"},
            {"student_id": s_absent["student_id"], "class_id": c1, "is_present": False, "timestamp": "2026-12-05T14:00:00"},
            {"student_id": s_no_phone["student_id"], "class_id": c1, "is_present": False, "timestamp": "2026-12-05T14:00:00"},
            {"student_id": s_no_consent["student_id"], "class_id": c1, "is_present": False, "timestamp": "2026-12-05T14:00:00"},
        ]

        summary = wa.notify_absent_students_for_session(
            teacher_id=t1,
            class_id=c1,
            class_name="ધોરણ 5 — વર્ગ અ",
            logs=logs,
            enrolled_students=enrolled,
            session_id=f"{c1}_2026-12-05T14:00",
            attendance_date="2026-12-05",
            date_str="05-12-2026",
            retry_backoff=0,
        )

        # Only 1 Meta API call made — strictly for the absent student with valid phone + consent!
        self.assertEqual(mock_post.call_count, 1)
        self.assertEqual(summary["absent_count"], 3)
        self.assertEqual(summary["sent"], 1)
        self.assertEqual(summary["skipped"], 2)
        self.assertEqual(summary["failed"], 0)

        # Verify Meta template payload contains student name, class, date, absent status
        sent_json = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_json["to"], "919820445566")
        self.assertEqual(sent_json["type"], "template")
        params = [p["text"] for p in sent_json["template"]["components"][0]["parameters"]]
        self.assertEqual(params[0], "Absent Student")
        self.assertEqual(params[1], "ધોરણ 5 — વર્ગ અ")
        self.assertEqual(params[2], "05-12-2026")
        self.assertIn("Absent", params[3])

        # Second invocation on the same date must prevent duplicate notification for s_absent
        summary_dup = wa.notify_absent_students_for_session(
            teacher_id=t1,
            class_id=c1,
            class_name="ધોરણ 5 — વર્ગ અ",
            logs=logs,
            enrolled_students=enrolled,
            session_id=f"{c1}_2026-12-05T14:05",
            attendance_date="2026-12-05",
            date_str="05-12-2026",
            retry_backoff=0,
        )
        self.assertEqual(mock_post.call_count, 1)
        self.assertEqual(summary_dup["duplicate_prevented"], 1)
        self.assertEqual(summary_dup["sent"], 0)

    # ---------- 4. Retries on transient errors & manual retry ----------

    @patch("src.services.whatsapp_service.requests.post")
    def test_transient_retry_and_manual_retry(self, mock_post):
        fail_500 = MagicMock()
        fail_500.status_code = 500
        fail_500.text = "Internal Error"
        fail_500.json.return_value = {"error": {"message": "Temporary server error", "code": 2}}

        ok_200 = MagicMock()
        ok_200.status_code = 200
        ok_200.json.return_value = {"messages": [{"id": "wamid.RETRY_OK"}]}

        # Fails all 3 attempts initially (initial + 2 retries), then succeeds on manual retry
        mock_post.side_effect = [fail_500, fail_500, fail_500, ok_200]

        t1 = db.create_teacher("t1@school.test", "Teacher One", "pass1")[0]["teacher_id"]
        c1 = db.create_class("STD5A", "ધોરણ 5 — વર્ગ અ", t1)[0]["class_id"]
        stu, _ = db.register_student_in_class(c1, "Retry Student", "5", None, "+919840123987", True)
        enrolled = db.get_class_enrolled_students(c1)

        summary = wa.notify_absent_students_for_session(
            teacher_id=t1,
            class_id=c1,
            class_name="ધોરણ 5 — વર્ગ અ",
            logs=[{"student_id": stu["student_id"], "class_id": c1, "is_present": False, "timestamp": "2026-12-05T14:10:00"}],
            enrolled_students=enrolled,
            session_id=f"{c1}_2026-12-05T14:10",
            attendance_date="2026-12-05",
            date_str="05-12-2026",
            max_retries=2,
            retry_backoff=0,
        )
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(mock_post.call_count, 3)

        notifs = db.get_notifications_for_teacher(t1)
        self.assertEqual(len(notifs), 1)
        self.assertEqual(notifs[0]["status"], "failed")
        # Access token must NEVER leak into stored error messages
        self.assertNotIn("test_secret_token_do_not_leak", notifs[0]["error_message"])

        # Manual retry succeeds
        ok, msg = wa.retry_notification_entry(notifs[0]["id"], t1, max_retries=0, retry_backoff=0)
        self.assertTrue(ok, msg)
        updated = db.get_notification_by_id(notifs[0]["id"])
        self.assertEqual(updated["status"], "sent")
        self.assertEqual(updated["wa_message_id"], "wamid.RETRY_OK")

    # ---------- 5. Non-retryable 400 & network ConnectionError ----------

    @patch("src.services.whatsapp_service.requests.post")
    def test_non_retryable_400_and_connection_error(self, mock_post):
        import requests

        bad_400 = MagicMock()
        bad_400.status_code = 400
        bad_400.text = "Invalid template"
        bad_400.json.return_value = {"error": {"message": "Template name does not exist", "code": 132001}}
        mock_post.return_value = bad_400

        res_400 = wa.send_whatsapp_template_message(
            "+919850123456", "Student A", "Class 5", "05-12-2026", max_retries=2, retry_backoff=0
        )
        self.assertFalse(res_400["ok"])
        self.assertEqual(res_400["status"], "failed")
        self.assertEqual(mock_post.call_count, 1)  # 400 is NOT retried

        mock_post.reset_mock()
        mock_post.side_effect = requests.ConnectionError("DNS unreachable")
        res_net = wa.send_whatsapp_template_message(
            "+919850123456", "Student A", "Class 5", "05-12-2026", max_retries=2, retry_backoff=0
        )
        self.assertFalse(res_net["ok"])
        self.assertEqual(res_net["status"], "failed")
        self.assertEqual(mock_post.call_count, 3)  # Initial + 2 retries

    # ---------- 6. Full Streamlit AppTest E2E workflow ----------

    @patch("src.services.whatsapp_service.requests.post")
    def test_streamlit_e2e_workflow(self, mock_post):
        from streamlit.testing.v1 import AppTest

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"messages": [{"id": "wamid.E2E_123"}]}
        mock_post.return_value = mock_resp

        t1 = db.create_teacher("e2e@school.test", "શ્રી નીરવ", "pass123")[0]["teacher_id"]
        c1 = db.create_class("STD5A", "ધોરણ 5 — વર્ગ અ", t1)[0]["class_id"]
        s1, _ = db.register_student_in_class(
            c1, "આયુષી", "1",
            {"model": "buffalo_l", "dim": 512, "embeddings": [[0.1] * 512]},
            parent_whatsapp="+919860111222", whatsapp_consent=True,
        )
        s2, _ = db.register_student_in_class(
            c1, "રિયા", "2",
            {"model": "buffalo_l", "dim": 512, "embeddings": [[0.2] * 512]},
            parent_whatsapp="+919860333444", whatsapp_consent=True,
        )

        app_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")
        at = AppTest.from_file(app_path, default_timeout=20)
        at.run()
        self.assertFalse(at.exception)

        # Log in & view Dashboard
        at.session_state["is_logged_in"] = True
        at.session_state["user_role"] = "teacher"
        at.session_state["teacher_data"] = {"teacher_id": t1, "username": "e2e@school.test", "name": "શ્રી નીરવ"}
        at.session_state["selected_standard"] = "ધોરણ 5"
        at.session_state["selected_division"] = "વર્ગ અ"
        at.run()
        self.assertFalse(at.exception)

        # View Students page
        at.session_state["active_nav"] = "students"
        at.run()
        self.assertFalse(at.exception)

        # View Take Attendance & simulate recognition (s1 Present, s2 Absent)
        at.session_state["active_nav"] = "attendance"
        at.run()
        self.assertFalse(at.exception)

        at.session_state["att_session"] = {
            "class_id": c1,
            "class_label": "ધોરણ 5 — વર્ગ અ",
            "photos_processed": 1,
            "faces_detected": 1,
            "present": {s1["student_id"]: {"similarity": 0.88, "photo": 1}},
            "review": [],
            "unknown_faces": [],
            "rejected": [],
            "errors": [],
        }
        at.session_state["att_decisions"] = {}
        at.session_state["att_editor_version"] += 1
        at.run()
        self.assertFalse(at.exception)

        save_btn = next(b for b in at.button if b.key == "btn_confirm_att")
        save_btn.click().run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state["att_session"])

        # Only s2 (absent) triggered WhatsApp API
        self.assertEqual(mock_post.call_count, 1)
        self.assertEqual(mock_post.call_args.kwargs["json"]["to"], "919860333444")

        # Navigate to History & WhatsApp Notifications pages
        at.session_state["active_nav"] = "history"
        at.run()
        self.assertFalse(at.exception)

        at.session_state["active_nav"] = "notifications"
        at.run()
        self.assertFalse(at.exception)


if __name__ == "__main__":
    unittest.main()
