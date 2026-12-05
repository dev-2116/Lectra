"""
Comprehensive automated tests for Fast2SMS Indian (+91) SMS notifications,
DLT payload construction, duplicate prevention, retries, attendance corrections,
and Streamlit UI integration.

Uses an isolated temporary SQLite database and mocks Fast2SMS HTTP calls.
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import src.database.local_db as ldb
import src.database.db as db
import src.services.sms_service as sms


class TestFast2SMSNotifications(unittest.TestCase):
    def setUp(self):
        self._tmp_dir = tempfile.TemporaryDirectory()
        self._orig_db_path = ldb.DB_PATH
        self._orig_supabase = db.supabase
        ldb.DB_PATH = os.path.join(self._tmp_dir.name, "test_lectra_sms.db")
        db.supabase = None
        ldb.init_db()

        self._env_keys = (
            "FAST2SMS_API_KEY",
            "FAST2SMS_ROUTE",
            "FAST2SMS_SENDER_ID",
            "FAST2SMS_DLT_MESSAGE_ID",
            "FAST2SMS_DLT_TEMPLATE_ID",
            "FAST2SMS_DLT_ENTITY_ID",
            "FAST2SMS_TEMPLATE_TEXT",
            "SMS_ENABLED",
        )
        self._orig_env = {k: os.environ.get(k) for k in self._env_keys}

        os.environ["FAST2SMS_API_KEY"] = "test_fast2sms_secret_key"
        os.environ["FAST2SMS_ROUTE"] = "dlt"
        os.environ["FAST2SMS_SENDER_ID"] = "BHILVN"
        os.environ["FAST2SMS_DLT_MESSAGE_ID"] = "164501"
        os.environ["FAST2SMS_DLT_TEMPLATE_ID"] = "1007168000000012345"
        os.environ["FAST2SMS_DLT_ENTITY_ID"] = "1001000000000012345"
        os.environ["SMS_ENABLED"] = "true"

    def tearDown(self):
        ldb.DB_PATH = self._orig_db_path
        db.supabase = self._orig_supabase
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp_dir.cleanup()

    # ---------- 1. Indian (+91) mobile validation & masking ----------

    def test_indian_mobile_validation_and_masking(self):
        valid_cases = [
            ("+919876543210", "+919876543210"),
            ("9876543210", "+919876543210"),
            ("09876543210", "+919876543210"),
            ("91 98765-43210", "+919876543210"),
            ("00919876543210", "+919876543210"),
        ]
        for raw, expected in valid_cases:
            ok, norm, err = sms.validate_and_normalize_indian_mobile(raw)
            self.assertTrue(ok, f"Expected valid for {raw}, got err={err}")
            self.assertEqual(norm, expected)

        invalid_cases = [
            "",
            "   ",
            "+14155552671",      # Non-Indian (+1)
            "+447911123456",     # Non-Indian (+44)
            "5123456789",        # Does not start with 6-9
            "12345",             # Too short
            "abc9876543",        # Non-digits
            "+919999999999",     # Repeated dummy digits
        ]
        for raw in invalid_cases:
            ok, norm, err = sms.validate_and_normalize_indian_mobile(raw)
            self.assertFalse(ok, f"Expected invalid for {raw}")
            self.assertIsNone(norm)
            self.assertTrue(bool(err))

        self.assertEqual(sms.mask_mobile_number("+919876543210"), "+91 ******3210")

    # ---------- 2. Student registration, update & authorization ----------

    def test_student_mobile_registration_and_authorized_update(self):
        t1 = db.create_teacher("t1@school.test", "Teacher One", "pass1")[0]["teacher_id"]
        t2 = db.create_teacher("t2@school.test", "Teacher Two", "pass2")[0]["teacher_id"]
        c1 = db.create_class("STD5A", "ધોરણ 5 — વર્ગ અ", t1)[0]["class_id"]

        stu, err = db.register_student_in_class(
            c1,
            "આયુષી પટેલ",
            "1",
            face_embedding={"model": "buffalo_l", "dim": 512, "embeddings": [[0.1] * 512]},
            parent_mobile="+919876543210",
            sms_consent=True,
        )
        self.assertIsNone(err)
        self.assertIsNotNone(stu)

        enrolled = db.get_class_enrolled_students(c1)
        self.assertEqual(len(enrolled), 1)
        self.assertEqual(enrolled[0]["parent_mobile"], "+919876543210")
        self.assertTrue(enrolled[0]["sms_consent"])

        # Unauthorized teacher t2 cannot modify t1's student
        denied = db.update_student_details(
            enrolled[0]["student_id"],
            name="Hacked",
            roll_no="1",
            class_id=c1,
            parent_mobile="+919811112222",
            teacher_id=t2,
        )
        self.assertFalse(denied)

        # Authorized teacher t1 updates parent mobile & consent
        allowed = db.update_student_details(
            enrolled[0]["student_id"],
            name="આયુષી પટેલ",
            roll_no="1",
            class_id=c1,
            parent_mobile="+919811122233",
            sms_consent=False,
            teacher_id=t1,
        )
        self.assertTrue(allowed)
        enrolled_after = db.get_class_enrolled_students(c1)
        self.assertEqual(enrolled_after[0]["parent_mobile"], "+919811122233")
        self.assertFalse(enrolled_after[0]["sms_consent"])

    # ---------- 3. DLT & DLT_MANUAL payload + absent-only & dedup ----------

    @patch("src.services.sms_service.requests.post")
    def test_absence_only_sms_dlt_payload_and_session_dedup(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "return": True,
            "request_id": "F2S_REQ_998877",
            "message": ["SMS sent successfully."],
        }
        mock_post.return_value = mock_resp

        t1 = db.create_teacher("t1@school.test", "Teacher One", "pass1")[0]["teacher_id"]
        c1 = db.create_class("STD5A", "ધોરણ 5 — વર્ગ અ", t1)[0]["class_id"]

        s_present, _ = db.register_student_in_class(c1, "Present Student", "1", None, "+919810112233", True)
        s_absent, _ = db.register_student_in_class(c1, "Absent Student", "2", None, "+919820445566", True)
        s_no_phone, _ = db.register_student_in_class(c1, "No Phone Student", "3", None, None, True)
        s_no_consent, _ = db.register_student_in_class(c1, "No Consent Student", "4", None, "+919830778899", False)

        enrolled = db.get_class_enrolled_students(c1)
        logs = [
            {"student_id": s_present["student_id"], "class_id": c1, "is_present": True, "timestamp": "2026-12-05T16:00:00"},
            {"student_id": s_absent["student_id"], "class_id": c1, "is_present": False, "timestamp": "2026-12-05T16:00:00"},
            {"student_id": s_no_phone["student_id"], "class_id": c1, "is_present": False, "timestamp": "2026-12-05T16:00:00"},
            {"student_id": s_no_consent["student_id"], "class_id": c1, "is_present": False, "timestamp": "2026-12-05T16:00:00"},
        ]

        session_id = f"{c1}_2026-12-05T16:00"
        summary = sms.notify_absent_students_for_session(
            teacher_id=t1,
            class_id=c1,
            class_name="ધોરણ 5 — વર્ગ અ",
            logs=logs,
            enrolled_students=enrolled,
            session_id=session_id,
            attendance_date="2026-12-05",
            date_str="05-12-2026",
            retry_backoff=0,
        )

        # Only 1 Fast2SMS API call made — strictly for s_absent
        self.assertEqual(mock_post.call_count, 1)
        self.assertEqual(summary["absent_count"], 3)
        self.assertEqual(summary["sent"], 1)
        self.assertEqual(summary["skipped"], 2)
        self.assertEqual(summary["failed"], 0)

        sent_headers = mock_post.call_args.kwargs["headers"]
        sent_json = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_headers["authorization"], "test_fast2sms_secret_key")
        self.assertEqual(sent_json["route"], "dlt")
        self.assertEqual(sent_json["sender_id"], "BHILVN")
        self.assertEqual(sent_json["message"], "164501")
        self.assertEqual(sent_json["numbers"], "9820445566")
        self.assertEqual(sent_json["variables_values"], "Absent Student|ધોરણ 5 — વર્ગ અ|05-12-2026|Absent")

        # Verify stored provider response & request_id in DB
        stored_logs = db.get_sms_notifications_for_teacher(t1)
        sent_entry = next(x for x in stored_logs if x["message_status"] == "sent")
        self.assertEqual(sent_entry["provider_request_id"], "F2S_REQ_998877")
        self.assertEqual(sent_entry["provider_response"]["return"], True)
        self.assertEqual(sent_entry["attendance_session_id"], session_id)

        # Duplicate prevention for the same attendance session
        summary_dup = sms.notify_absent_students_for_session(
            teacher_id=t1,
            class_id=c1,
            class_name="ધોરણ 5 — વર્ગ અ",
            logs=logs,
            enrolled_students=enrolled,
            session_id=session_id,
            attendance_date="2026-12-05",
            date_str="05-12-2026",
            retry_backoff=0,
        )
        self.assertEqual(mock_post.call_count, 1)
        self.assertEqual(summary_dup["duplicate_prevented"], 1)
        self.assertEqual(summary_dup["sent"], 0)

        # Verify dlt_manual route payload shape too
        os.environ["FAST2SMS_ROUTE"] = "dlt_manual"
        manual_payload, manual_text = sms.build_fast2sms_payload(
            "+919820445566", "Absent Student", "Class 5", "05-12-2026", "Absent"
        )
        self.assertEqual(manual_payload["route"], "dlt_manual")
        self.assertEqual(manual_payload["template_id"], "1007168000000012345")
        self.assertEqual(manual_payload["entity_id"], "1001000000000012345")
        self.assertIn("Absent Student", manual_text)

    # ---------- 4. Provider rejection (HTTP 200 return=false) & retries ----------

    @patch("src.services.sms_service.requests.post")
    def test_provider_false_and_retries(self, mock_post):
        # Even on HTTP 200, return=False from Fast2SMS MUST be marked failed (not sent!)
        dlt_err = MagicMock()
        dlt_err.status_code = 200
        dlt_err.json.return_value = {
            "return": False,
            "status_code": 424,
            "message": "Invalid Message ID or DLT Template",
        }
        mock_post.return_value = dlt_err

        res_424 = sms.send_sms_via_fast2sms(
            "+919850123456", "Student A", "Class 5", "05-12-2026", max_retries=2, retry_backoff=0
        )
        self.assertFalse(res_424["ok"])
        self.assertEqual(res_424["status"], "failed")
        self.assertIsNone(res_424["provider_request_id"])
        self.assertEqual(mock_post.call_count, 1)  # 200 return=False is not retried

        # Transient ConnectionError retries max_retries times, then succeeds on manual retry
        mock_post.reset_mock()
        ok_200 = MagicMock()
        ok_200.status_code = 200
        ok_200.json.return_value = {"return": True, "request_id": "F2S_RETRY_OK", "message": ["SMS sent."]}
        mock_post.side_effect = [
            requests.ConnectionError("Timeout"),
            requests.ConnectionError("Timeout"),
            requests.ConnectionError("Timeout"),
            ok_200,
        ]

        t1 = db.create_teacher("t1@school.test", "Teacher One", "pass1")[0]["teacher_id"]
        c1 = db.create_class("STD5A", "ધોરણ 5 — વર્ગ અ", t1)[0]["class_id"]
        stu, _ = db.register_student_in_class(c1, "Retry Student", "5", None, "+919840123987", True)
        enrolled = db.get_class_enrolled_students(c1)

        summary = sms.notify_absent_students_for_session(
            teacher_id=t1,
            class_id=c1,
            class_name="ધોરણ 5 — વર્ગ અ",
            logs=[{"student_id": stu["student_id"], "class_id": c1, "is_present": False, "timestamp": "2026-12-05T16:10:00"}],
            enrolled_students=enrolled,
            session_id=f"{c1}_2026-12-05T16:10",
            attendance_date="2026-12-05",
            date_str="05-12-2026",
            max_retries=2,
            retry_backoff=0,
        )
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(mock_post.call_count, 3)

        notifs = db.get_sms_notifications_for_teacher(t1)
        self.assertEqual(len(notifs), 1)
        self.assertEqual(notifs[0]["message_status"], "failed")
        self.assertNotIn("test_fast2sms_secret_key", str(notifs[0]))

        ok, msg = sms.retry_sms_notification_entry(notifs[0]["id"], t1, max_retries=0, retry_backoff=0)
        self.assertTrue(ok, msg)
        updated = db.get_sms_notification_by_id(notifs[0]["id"])
        self.assertEqual(updated["message_status"], "sent")
        self.assertEqual(updated["provider_request_id"], "F2S_RETRY_OK")

    # ---------- 5. Streamlit E2E workflow + attendance correction ----------

    @patch("src.services.sms_service.requests.post")
    def test_streamlit_e2e_workflow_and_attendance_correction(self, mock_post):
        from streamlit.testing.v1 import AppTest

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "return": True,
            "request_id": "F2S_E2E_001",
            "message": ["SMS sent successfully."],
        }
        mock_post.return_value = mock_resp

        t1 = db.create_teacher("e2e@school.test", "શ્રી નીરવ", "pass123")[0]["teacher_id"]
        c1 = db.create_class("STD5A", "ધોરણ 5 — વર્ગ અ", t1)[0]["class_id"]
        s1, _ = db.register_student_in_class(
            c1, "આયુષી", "1",
            {"model": "buffalo_l", "dim": 512, "embeddings": [[0.1] * 512]},
            parent_mobile="+919860111222", sms_consent=True,
        )
        s2, _ = db.register_student_in_class(
            c1, "રિયા", "2",
            {"model": "buffalo_l", "dim": 512, "embeddings": [[0.2] * 512]},
            parent_mobile="+919860333444", sms_consent=True,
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

        # Take Attendance: AI initially puts s1=Present, s2 in review queue
        at.session_state["active_nav"] = "attendance"
        at.run()
        self.assertFalse(at.exception)

        at.session_state["att_session"] = {
            "class_id": c1,
            "class_label": "ધોરણ 5 — વર્ગ અ",
            "photos_processed": 1,
            "faces_detected": 1,
            "present": {s1["student_id"]: {"similarity": 0.88, "photo": 1}},
            "review": [{"student_id": s2["student_id"], "similarity": 0.36, "photo": 1, "crop": None}],
            "unknown_faces": [],
            "rejected": [],
            "errors": [],
        }
        at.session_state["att_decisions"] = {}
        at.session_state["att_editor_version"] += 1
        at.run()
        self.assertFalse(at.exception)

        # Teacher corrects s2 from review queue -> Present (so both s1 and s2 are now Present!)
        confirm_s2 = next(b for b in at.button if b.key == f"rev_yes_{s2['student_id']}")
        confirm_s2.click().run()
        self.assertFalse(at.exception)

        save_btn = next(b for b in at.button if b.key == "btn_confirm_att")
        save_btn.click().run()
        self.assertFalse(at.exception)

        # Since teacher corrected s2 to Present, ZERO SMS must be sent!
        self.assertEqual(mock_post.call_count, 0)

        # Now test an attendance session where s2 remains Absent -> SMS sent only to s2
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
        save_btn2 = next(b for b in at.button if b.key == "btn_confirm_att")
        save_btn2.click().run()
        self.assertFalse(at.exception)

        self.assertEqual(mock_post.call_count, 1)
        self.assertEqual(mock_post.call_args.kwargs["json"]["numbers"], "9860333444")

        # Navigate to Reports & History and SMS Notifications pages
        at.session_state["active_nav"] = "history"
        at.run()
        self.assertFalse(at.exception)

        at.session_state["active_nav"] = "notifications"
        at.run()
        self.assertFalse(at.exception)


if __name__ == "__main__":
    unittest.main()
