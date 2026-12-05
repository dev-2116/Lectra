"""
Fast2SMS BulkV2 API integration & Indian (+91) mobile number validation.

Handles:
- Strict Indian mobile number validation (+91[6-9]XXXXXXXXX), normalization & masking
- Secure Fast2SMS & TRAI DLT credential loading from environment variables
- DLT ('dlt' / 'dlt_manual') and Quick ('q') SMS dispatch with strict provider confirmation
- Exponential-backoff retries on transient network/5xx failures
- Absence-only filtering, per-session deduplication, and full delivery audit logging
"""

import os
import re
import time
from datetime import datetime

import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

FAST2SMS_ENDPOINT = "https://www.fast2sms.com/dev/bulkV2"
INDIAN_E164_REGEX = re.compile(r"^\+91[6-9]\d{9}$")
RETRYABLE_HTTP_CODES = {429, 500, 502, 503, 504}
DEFAULT_TEMPLATE_TEXT = (
    "Dear Parent, {student_name} ({class_name}) is marked {status} on {date}. "
    "- Shree Bhilvan Primary School"
)


# ================= INDIAN (+91) MOBILE VALIDATION & MASKING =================

def validate_and_normalize_indian_mobile(raw_number):
    """
    Validates and normalizes an Indian parent/guardian mobile number to '+91XXXXXXXXXX'.

    Accepts: '+919876543210', '9876543210', '09876543210', '919876543210', '00919876543210'
    (whitespace, hyphens, and parentheses are stripped).
    Rejects non-Indian numbers, numbers not starting with 6-9, and all-identical digits.

    Returns:
        (is_valid: bool, normalized_e164: str | None, error_message: str | None)
    """
    if raw_number is None or not str(raw_number).strip():
        return False, None, "વાલીનો ભારતીય મોબાઇલ નંબર (+91) દાખલ કરવો ફરજિયાત છે."

    cleaned = re.sub(r"[\s\-\(\)\.]+", "", str(raw_number).strip())
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]

    if cleaned.startswith("+"):
        if not cleaned.startswith("+91"):
            return False, None, "માત્ર ભારતીય મોબાઇલ નંબર (+91) માન્ય છે (દા.ત. +919876543210)."
        normalized = cleaned
    else:
        if not cleaned.isdigit():
            return False, None, "અમાન્ય મોબાઇલ નંબર. માત્ર અંકો અને +91 વાપરો (દા.ત. +919876543210)."

        if len(cleaned) == 10 and cleaned[0] in "6789":
            normalized = f"+91{cleaned}"
        elif len(cleaned) == 11 and cleaned.startswith("0") and cleaned[1] in "6789":
            normalized = f"+91{cleaned[1:]}"
        elif len(cleaned) == 12 and cleaned.startswith("91") and cleaned[2] in "6789":
            normalized = f"+{cleaned}"
        else:
            return False, None, "માન્ય 10-અંકનો ભારતીય મોબાઇલ નંબર દાખલ કરો (દા.ત. +919876543210)."

    if not INDIAN_E164_REGEX.match(normalized):
        return False, None, "ભારતીય મોબાઇલ નંબર +91 પછી 6, 7, 8 અથવા 9 થી શરૂ થતો 10-અંકનો હોવો જોઈએ."

    subscriber = normalized[3:]
    if len(set(subscriber)) <= 1:
        return False, None, "કૃપા કરીને સાચો અને માન્ય મોબાઇલ નંબર દાખલ કરો."

    return True, normalized, None


def mask_mobile_number(phone):
    """Masks middle digits of an Indian mobile number for secure UI display."""
    if not phone:
        return "—"
    s = str(phone).strip()
    if len(s) <= 6:
        return "*" * len(s)
    prefix = "+91" if s.startswith("+91") else s[:2]
    return f"{prefix} ******{s[-4:]}"


# ================= CREDENTIAL & DLT CONFIGURATION =================

def _read_setting(env_name, secret_name=None, default=""):
    val = os.getenv(env_name)
    if val is not None and str(val).strip():
        return str(val).strip()

    if secret_name:
        try:
            import streamlit as st
            if hasattr(st, "secrets") and secret_name in st.secrets:
                sval = st.secrets.get(secret_name)
                if sval is not None and str(sval).strip():
                    return str(sval).strip()
        except Exception:
            pass

    return default


def get_sms_config():
    """Loads Fast2SMS & TRAI DLT configuration from environment variables (with st.secrets fallback)."""
    enabled_raw = _read_setting("SMS_ENABLED", "sms_enabled", "true").lower()
    route = _read_setting("FAST2SMS_ROUTE", "fast2sms_route", "dlt").lower()
    return {
        "enabled": enabled_raw not in ("0", "false", "no", "off"),
        "api_key": _read_setting("FAST2SMS_API_KEY", "fast2sms_api_key", ""),
        "route": route,
        "sender_id": _read_setting("FAST2SMS_SENDER_ID", "fast2sms_sender_id", ""),
        "dlt_message_id": _read_setting("FAST2SMS_DLT_MESSAGE_ID", "fast2sms_dlt_message_id", ""),
        "dlt_template_id": _read_setting("FAST2SMS_DLT_TEMPLATE_ID", "fast2sms_dlt_template_id", ""),
        "dlt_entity_id": _read_setting("FAST2SMS_DLT_ENTITY_ID", "fast2sms_dlt_entity_id", ""),
        "template_text": _read_setting("FAST2SMS_TEMPLATE_TEXT", "fast2sms_template_text", DEFAULT_TEMPLATE_TEXT),
    }


def is_sms_configured(config=None):
    """Validates Fast2SMS API credentials and required DLT fields for the active route."""
    cfg = config or get_sms_config()
    if not cfg.get("enabled"):
        return False, ["SMS_ENABLED=false"]

    missing = []
    if not cfg.get("api_key"):
        missing.append("FAST2SMS_API_KEY")

    route = cfg.get("route", "dlt")
    if route == "dlt":
        if not cfg.get("sender_id"):
            missing.append("FAST2SMS_SENDER_ID")
        if not cfg.get("dlt_message_id"):
            missing.append("FAST2SMS_DLT_MESSAGE_ID")
    elif route == "dlt_manual":
        if not cfg.get("sender_id"):
            missing.append("FAST2SMS_SENDER_ID")
        if not cfg.get("dlt_template_id"):
            missing.append("FAST2SMS_DLT_TEMPLATE_ID")
        if not cfg.get("dlt_entity_id"):
            missing.append("FAST2SMS_DLT_ENTITY_ID")
    elif route != "q":
        missing.append(f"Invalid FAST2SMS_ROUTE='{route}'")

    return len(missing) == 0, missing


# ================= MESSAGE & PAYLOAD BUILDER =================

def format_absence_sms_text(student_name, class_name, date_str, status_text="Absent", template_text=None):
    """Renders the approved SMS message text containing student name, class/subject, date, and status."""
    tpl = template_text or DEFAULT_TEMPLATE_TEXT
    try:
        return tpl.format(
            student_name=str(student_name),
            class_name=str(class_name),
            date=str(date_str),
            status=str(status_text),
        )
    except Exception:
        return f"Dear Parent, {student_name} ({class_name}) is marked {status_text} on {date_str}."


def build_fast2sms_payload(to_mobile_e164, student_name, class_name, date_str, status_text="Absent", config=None):
    """Builds the Fast2SMS BulkV2 API payload for 'dlt', 'dlt_manual', or 'q' route."""
    cfg = config or get_sms_config()
    ten_digit = str(to_mobile_e164).strip().lstrip("+")
    if ten_digit.startswith("91") and len(ten_digit) == 12:
        ten_digit = ten_digit[2:]

    route = cfg.get("route", "dlt")
    rendered_text = format_absence_sms_text(
        student_name, class_name, date_str, status_text=status_text, template_text=cfg.get("template_text")
    )

    if route == "dlt":
        # Fast2SMS DLT route limits each variable value to 40 chars
        variables_values = "|".join([
            str(student_name)[:40],
            str(class_name)[:40],
            str(date_str)[:40],
            str(status_text)[:40],
        ])
        return {
            "route": "dlt",
            "sender_id": cfg["sender_id"],
            "message": cfg["dlt_message_id"],
            "variables_values": variables_values,
            "numbers": ten_digit,
            "sms_details": 1,
        }, rendered_text

    if route == "dlt_manual":
        return {
            "route": "dlt_manual",
            "sender_id": cfg["sender_id"],
            "message": rendered_text,
            "template_id": cfg["dlt_template_id"],
            "entity_id": cfg["dlt_entity_id"],
            "numbers": ten_digit,
            "sms_details": 1,
        }, rendered_text

    return {
        "route": "q",
        "message": rendered_text,
        "numbers": ten_digit,
        "sms_details": 1,
    }, rendered_text


# ================= FAST2SMS HTTP DISPATCH =================

def _sanitize_provider_response(raw_body):
    """Removes any sensitive fields before storing Fast2SMS provider responses."""
    if not isinstance(raw_body, dict):
        return {"raw": str(raw_body)[:500]}
    sanitized = {}
    for k, v in raw_body.items():
        if "auth" in str(k).lower() or "key" in str(k).lower() or "token" in str(k).lower():
            continue
        sanitized[k] = v
    return sanitized


def send_sms_via_fast2sms(
    to_mobile_e164,
    student_name,
    class_name,
    date_str,
    status_text="Absent",
    max_retries=2,
    retry_backoff=0.6,
    timeout=8,
    config=None,
):
    """
    Sends an SMS through Fast2SMS BulkV2 API with strict provider confirmation.
    Only marks 'sent' when HTTP 2xx AND provider JSON has return=True and a valid request_id.
    Retries transient network/429/5xx errors; never exposes API keys.
    """
    cfg = config or get_sms_config()
    rendered_preview = format_absence_sms_text(
        student_name, class_name, date_str, status_text=status_text, template_text=cfg.get("template_text")
    )

    ready, missing = is_sms_configured(cfg)
    if not ready:
        return {
            "ok": False,
            "status": "skipped",
            "provider_request_id": None,
            "provider_response": None,
            "message_text": rendered_preview,
            "error": f"Fast2SMS API ગોઠવેલ નથી ({', '.join(missing)})",
            "retry_count": 0,
        }

    is_valid, normalized_mobile, phone_err = validate_and_normalize_indian_mobile(to_mobile_e164)
    if not is_valid:
        return {
            "ok": False,
            "status": "skipped",
            "provider_request_id": None,
            "provider_response": None,
            "message_text": rendered_preview,
            "error": phone_err,
            "retry_count": 0,
        }

    payload, rendered_text = build_fast2sms_payload(
        normalized_mobile, student_name, class_name, date_str, status_text=status_text, config=cfg
    )
    headers = {
        "authorization": cfg["api_key"],
        "Content-Type": "application/json",
    }

    last_error = None
    last_provider_resp = None
    attempts = 0

    for attempt in range(max_retries + 1):
        attempts = attempt
        try:
            resp = requests.post(FAST2SMS_ENDPOINT, headers=headers, json=payload, timeout=timeout)
            try:
                body = resp.json()
            except Exception:
                body = {"http_status": resp.status_code, "raw": resp.text[:300]}

            last_provider_resp = _sanitize_provider_response(body)

            # Strict delivery acceptance check: HTTP 2xx AND return=True AND non-empty request_id
            if 200 <= resp.status_code < 300 and isinstance(body, dict) and body.get("return") is True:
                req_id = body.get("request_id")
                if req_id:
                    return {
                        "ok": True,
                        "status": "sent",
                        "provider_request_id": str(req_id),
                        "provider_response": last_provider_resp,
                        "message_text": rendered_text,
                        "error": None,
                        "retry_count": attempt,
                    }
                last_error = "Fast2SMS response missing request_id confirmation"
                break

            # Extract provider error reason
            msg_val = body.get("message") if isinstance(body, dict) else resp.text[:200]
            if isinstance(msg_val, list):
                msg_val = "; ".join(str(m) for m in msg_val)
            code_val = body.get("status_code") if isinstance(body, dict) else None
            last_error = (
                f"HTTP {resp.status_code} (code {code_val}): {msg_val}"
                if code_val
                else f"HTTP {resp.status_code}: {msg_val}"
            )

            if resp.status_code not in RETRYABLE_HTTP_CODES or attempt == max_retries:
                break
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = f"નેટવર્ક ભૂલ: {type(exc).__name__}"
            last_provider_resp = {"error": last_error}
            if attempt == max_retries:
                break
        except Exception as exc:
            last_error = f"અણધારી ભૂલ: {exc}"
            last_provider_resp = {"error": last_error}
            break

        if retry_backoff > 0:
            time.sleep(retry_backoff * (2 ** attempt))

    return {
        "ok": False,
        "status": "failed",
        "provider_request_id": None,
        "provider_response": last_provider_resp,
        "message_text": rendered_text,
        "error": last_error or "Unknown Fast2SMS API error",
        "retry_count": attempts,
    }


# ================= ORCHESTRATION FOR ATTENDANCE WORKFLOW =================

def notify_absent_students_for_session(
    teacher_id,
    class_id,
    class_name,
    logs,
    enrolled_students,
    session_id,
    attendance_date=None,
    date_str=None,
    max_retries=2,
    retry_backoff=0.5,
):
    """
    Identifies absent students from confirmed attendance logs, prevents duplicate SMS
    for the same attendance session, handles missing numbers/consent/API errors,
    dispatches Fast2SMS messages, and saves notification history.

    Present students (is_present=True) are strictly excluded.
    Never raises exceptions that interrupt attendance marking.
    """
    from src.database.db import has_sent_sms_notification, create_sms_notification_log

    att_date = attendance_date or datetime.now().strftime("%Y-%m-%d")
    disp_date = date_str or datetime.now().strftime("%d-%m-%Y")
    cfg = get_sms_config()

    student_map = {s["student_id"]: s for s in (enrolled_students or [])}
    seen_student_ids = set()

    summary = {
        "absent_count": 0,
        "sent": 0,
        "failed": 0,
        "skipped": 0,
        "duplicate_prevented": 0,
        "results": [],
    }

    for log in (logs or []):
        # Rule: Send SMS ONLY to parents of absent students; never notify present students.
        if bool(log.get("is_present", False)):
            continue

        sid = log.get("student_id")
        if sid is None or sid in seen_student_ids:
            continue
        seen_student_ids.add(sid)
        summary["absent_count"] += 1

        stu = student_map.get(sid, {})
        stu_name = stu.get("name") or log.get("student_name") or f"વિદ્યાર્થી {sid}"
        raw_phone = stu.get("parent_mobile") or log.get("parent_mobile")
        consent = stu.get("sms_consent", True)
        if consent is None:
            consent = True

        # Deduplicate strictly per student + attendance session
        dedup_key = f"{sid}_{session_id}"
        preview_text = format_absence_sms_text(
            stu_name, class_name, disp_date, status_text="Absent", template_text=cfg.get("template_text")
        )

        if has_sent_sms_notification(dedup_key):
            summary["duplicate_prevented"] += 1
            summary["results"].append({
                "student_id": sid,
                "student_name": stu_name,
                "message_status": "duplicate_prevented",
                "error": "આ તાસ માટે પહેલેથી જ SMS મોકલાયેલ છે",
            })
            continue

        if not bool(consent):
            entry = {
                "student_id": sid,
                "student_name": stu_name,
                "class_id": class_id,
                "class_name": class_name,
                "teacher_id": teacher_id,
                "attendance_session_id": session_id,
                "attendance_date": att_date,
                "dedup_key": dedup_key,
                "recipient_mobile": raw_phone,
                "sender_id": cfg.get("sender_id"),
                "route": cfg.get("route"),
                "message_text": preview_text,
                "message_status": "skipped",
                "provider_request_id": None,
                "provider_response": {"skipped_reason": "no_consent"},
                "error_message": "વાલીની SMS સંમતિ આપેલ નથી",
                "retry_count": 0,
            }
            create_sms_notification_log(entry)
            summary["skipped"] += 1
            summary["results"].append(entry)
            continue

        is_valid, norm_mobile, phone_err = validate_and_normalize_indian_mobile(raw_phone)
        if not is_valid:
            entry = {
                "student_id": sid,
                "student_name": stu_name,
                "class_id": class_id,
                "class_name": class_name,
                "teacher_id": teacher_id,
                "attendance_session_id": session_id,
                "attendance_date": att_date,
                "dedup_key": dedup_key,
                "recipient_mobile": raw_phone,
                "sender_id": cfg.get("sender_id"),
                "route": cfg.get("route"),
                "message_text": preview_text,
                "message_status": "skipped",
                "provider_request_id": None,
                "provider_response": {"skipped_reason": "invalid_or_missing_mobile"},
                "error_message": phone_err or "વાલીનો ભારતીય મોબાઇલ નંબર (+91) ઉપલબ્ધ નથી",
                "retry_count": 0,
            }
            create_sms_notification_log(entry)
            summary["skipped"] += 1
            summary["results"].append(entry)
            continue

        res = send_sms_via_fast2sms(
            to_mobile_e164=norm_mobile,
            student_name=stu_name,
            class_name=class_name,
            date_str=disp_date,
            status_text="Absent",
            max_retries=max_retries,
            retry_backoff=retry_backoff,
            config=cfg,
        )

        status = res["status"]
        entry = {
            "student_id": sid,
            "student_name": stu_name,
            "class_id": class_id,
            "class_name": class_name,
            "teacher_id": teacher_id,
            "attendance_session_id": session_id,
            "attendance_date": att_date,
            "dedup_key": dedup_key,
            "recipient_mobile": norm_mobile,
            "sender_id": cfg.get("sender_id"),
            "route": cfg.get("route"),
            "message_text": res.get("message_text") or preview_text,
            "message_status": status,
            "provider_request_id": res.get("provider_request_id"),
            "provider_response": res.get("provider_response"),
            "error_message": res.get("error"),
            "retry_count": res.get("retry_count", 0),
        }
        create_sms_notification_log(entry)
        summary[status] = summary.get(status, 0) + 1
        summary["results"].append(entry)

    return summary


def retry_sms_notification_entry(notif_id, teacher_id, max_retries=2, retry_backoff=0.5):
    """
    Retries a previously failed or skipped SMS notification after verifying teacher
    ownership and re-loading the student's latest parent mobile number & consent.
    """
    from src.database.db import (
        get_sms_notification_by_id,
        has_sent_sms_notification,
        update_sms_notification_log,
        get_class_enrolled_students,
    )

    notif = get_sms_notification_by_id(notif_id)
    if not notif:
        return False, "SMS સૂચના રેકોર્ડ મળ્યો નથી."

    if notif.get("teacher_id") != teacher_id:
        return False, "આ SMS ફરી મોકલવાની તમને પરવાનગી નથી."

    if notif.get("message_status") == "sent":
        return False, "આ SMS પહેલેથી જ સફળતાપૂર્વક મોકલાયેલ છે."

    dedup_key = notif.get("dedup_key")
    if dedup_key and has_sent_sms_notification(dedup_key):
        return False, "આ તાસ માટે SMS પહેલેથી મોકલાયેલ છે."

    cid = notif.get("class_id")
    sid = notif.get("student_id")
    enrolled = get_class_enrolled_students(cid) if cid else []
    stu = next((s for s in enrolled if s["student_id"] == sid), {})

    stu_name = stu.get("name") or notif.get("student_name") or f"વિદ્યાર્થી {sid}"
    raw_phone = stu.get("parent_mobile") or notif.get("recipient_mobile")
    consent = stu.get("sms_consent", True)
    if consent is None:
        consent = True

    if not bool(consent):
        update_sms_notification_log(notif_id, {
            "message_status": "skipped",
            "error_message": "વાલીની SMS સંમતિ આપેલ નથી",
        })
        return False, "વાલીની SMS સંમતિ આપેલ નથી."

    is_valid, norm_mobile, phone_err = validate_and_normalize_indian_mobile(raw_phone)
    if not is_valid:
        update_sms_notification_log(notif_id, {
            "message_status": "skipped",
            "error_message": phone_err,
        })
        return False, phone_err

    att_date = str(notif.get("attendance_date") or datetime.now().strftime("%Y-%m-%d"))
    try:
        disp_date = datetime.strptime(att_date[:10], "%Y-%m-%d").strftime("%d-%m-%Y")
    except Exception:
        disp_date = att_date

    class_name = notif.get("class_name") or "વર્ગ"
    res = send_sms_via_fast2sms(
        to_mobile_e164=norm_mobile,
        student_name=stu_name,
        class_name=class_name,
        date_str=disp_date,
        status_text="Absent",
        max_retries=max_retries,
        retry_backoff=retry_backoff,
    )

    new_retries = int(notif.get("retry_count") or 0) + 1 + int(res.get("retry_count") or 0)
    update_sms_notification_log(notif_id, {
        "recipient_mobile": norm_mobile,
        "message_text": res.get("message_text"),
        "message_status": res["status"],
        "provider_request_id": res.get("provider_request_id"),
        "provider_response": res.get("provider_response"),
        "error_message": res.get("error"),
        "retry_count": new_retries,
    })

    if res["ok"]:
        return True, f"{stu_name} ના વાલીને SMS સફળતાપૂર્વક મોકલાયો!"
    return False, res.get("error") or "SMS ફરી મોકલવામાં નિષ્ફળ."
