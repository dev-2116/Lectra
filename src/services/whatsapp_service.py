"""
Official Meta WhatsApp Business Cloud API integration & phone validation helpers.

Handles:
- Parent/Guardian WhatsApp number validation, E.164 normalization, and masking
- Secure credential loading from environment variables (with optional st.secrets fallback)
- Approved template message dispatch with exponential-backoff retries
- Absence-only filtering, per-(student, class, date) deduplication, and delivery logging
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

E164_REGEX = re.compile(r"^\+[1-9]\d{7,14}$")
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


# ================= PHONE VALIDATION & SECURITY =================

def validate_and_normalize_whatsapp(raw_number, default_country_code="+91"):
    """
    Validates and normalizes a parent/guardian WhatsApp number to E.164 format.

    Accepts E.164 (e.g. '+919876543210', '+14155552671') or standard 10-digit Indian
    mobile numbers ('9876543210', '09876543210', '919876543210').

    Returns:
        (is_valid: bool, normalized_e164: str | None, error_message: str | None)
    """
    if raw_number is None or not str(raw_number).strip():
        return False, None, "વાલીનો WhatsApp નંબર દાખલ કરવો ફરજિયાત છે."

    cleaned = re.sub(r"[\s\-\(\)\.]+", "", str(raw_number).strip())
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]

    if not cleaned.startswith("+"):
        if not cleaned.isdigit():
            return False, None, "અમાન્ય WhatsApp નંબર. માત્ર અંકો અને '+' દેશ કોડ વાપરો (દા.ત. +919876543210)."

        if len(cleaned) == 10 and cleaned[0] in "6789":
            cleaned = f"{default_country_code}{cleaned}"
        elif len(cleaned) == 11 and cleaned.startswith("0") and cleaned[1] in "6789":
            cleaned = f"{default_country_code}{cleaned[1:]}"
        elif len(cleaned) == 12 and cleaned.startswith("91") and cleaned[2] in "6789":
            cleaned = f"+{cleaned}"
        else:
            return False, None, "કૃપા કરીને દેશ કોડ સાથે માન્ય 10-અંકનો અથવા E.164 નંબર દાખલ કરો (દા.ત. +919876543210)."

    if not E164_REGEX.match(cleaned):
        return False, None, "WhatsApp નંબર માન્ય E.164 ફોર્મેટમાં હોવો જોઈએ (દા.ત. +919876543210)."

    digits_only = cleaned[1:]
    # Reject trivial fake patterns such as all identical subscriber digits (e.g. +919999999999)
    subscriber = digits_only[-10:] if len(digits_only) >= 10 else digits_only
    if len(set(subscriber)) <= 1:
        return False, None, "કૃપા કરીને સાચો અને માન્ય WhatsApp નંબર દાખલ કરો."

    return True, cleaned, None


def mask_phone_number(phone):
    """Masks middle digits of a phone number for secure display in UI tables/logs."""
    if not phone:
        return "—"
    s = str(phone).strip()
    if len(s) <= 6:
        return "*" * len(s)
    prefix = s[:3] if s.startswith("+") else s[:2]
    return f"{prefix} {'*' * max(len(s) - len(prefix) - 4, 4)}{s[-4:]}"


# ================= CREDENTIAL LOADING =================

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


def get_whatsapp_config():
    """Loads Meta WhatsApp Cloud API config from environment variables (with st.secrets fallback)."""
    enabled_raw = _read_setting("WHATSAPP_ENABLED", "whatsapp_enabled", "true").lower()
    return {
        "enabled": enabled_raw not in ("0", "false", "no", "off"),
        "access_token": _read_setting("WHATSAPP_ACCESS_TOKEN", "whatsapp_access_token", ""),
        "phone_number_id": _read_setting("WHATSAPP_PHONE_NUMBER_ID", "whatsapp_phone_number_id", ""),
        "template_name": _read_setting("WHATSAPP_TEMPLATE_NAME", "whatsapp_template_name", "student_absence_alert"),
        "template_language": _read_setting("WHATSAPP_TEMPLATE_LANGUAGE", "whatsapp_template_language", "en"),
        "api_version": _read_setting("WHATSAPP_API_VERSION", "whatsapp_api_version", "v21.0"),
    }


def is_whatsapp_configured(config=None):
    """Returns (is_ready: bool, missing_keys: list[str])."""
    cfg = config or get_whatsapp_config()
    if not cfg.get("enabled"):
        return False, ["WHATSAPP_ENABLED=false"]
    missing = []
    if not cfg.get("access_token"):
        missing.append("WHATSAPP_ACCESS_TOKEN")
    if not cfg.get("phone_number_id"):
        missing.append("WHATSAPP_PHONE_NUMBER_ID")
    return len(missing) == 0, missing


# ================= TEMPLATE & MESSAGE FORMATTING =================

def format_absence_message_preview(student_name, class_name, date_str, status_text="ગેરહાજર (Absent)"):
    """Human-readable summary matching the 4 template parameters for history & audit logs."""
    return (
        f"વિદ્યાર્થી: {student_name} | "
        f"ધોરણ/વિષય: {class_name} | "
        f"તારીખ: {date_str} | "
        f"સ્થિતિ: {status_text}"
    )


def build_absence_template_payload(
    to_phone_e164,
    student_name,
    class_name,
    date_str,
    status_text="Absent",
    template_name="student_absence_alert",
    language_code="en",
):
    """Builds the official Meta WhatsApp Business Cloud API template message payload."""
    to_digits = str(to_phone_e164).strip().lstrip("+")
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_digits,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language_code},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": str(student_name)[:120]},
                        {"type": "text", "text": str(class_name)[:120]},
                        {"type": "text", "text": str(date_str)[:60]},
                        {"type": "text", "text": str(status_text)[:60]},
                    ],
                }
            ],
        },
    }


# ================= META CLOUD API DISPATCH =================

def _extract_meta_error(response):
    try:
        body = response.json()
        err = body.get("error") or {}
        msg = err.get("message") or response.text
        code = err.get("code")
        return f"HTTP {response.status_code} (code {code}): {msg}" if code else f"HTTP {response.status_code}: {msg}"
    except Exception:
        return f"HTTP {response.status_code}: {response.text[:200]}"


def send_whatsapp_template_message(
    to_phone_e164,
    student_name,
    class_name,
    date_str,
    status_text="Absent (ગેરહાજર)",
    max_retries=2,
    retry_backoff=0.6,
    timeout=8,
    config=None,
):
    """
    Sends an approved template message via the official Meta WhatsApp Business Cloud API.
    Retries transient failures (429/5xx/timeouts) with exponential backoff.
    Never throws uncaught exceptions and never exposes access tokens.
    """
    cfg = config or get_whatsapp_config()
    ready, missing = is_whatsapp_configured(cfg)
    if not ready:
        return {
            "ok": False,
            "status": "skipped",
            "wa_message_id": None,
            "error": f"WhatsApp API ગોઠવેલ નથી ({', '.join(missing)})",
            "retry_count": 0,
        }

    is_valid, normalized_phone, phone_err = validate_and_normalize_whatsapp(to_phone_e164)
    if not is_valid:
        return {
            "ok": False,
            "status": "skipped",
            "wa_message_id": None,
            "error": phone_err,
            "retry_count": 0,
        }

    url = f"https://graph.facebook.com/{cfg['api_version']}/{cfg['phone_number_id']}/messages"
    headers = {
        "Authorization": f"Bearer {cfg['access_token']}",
        "Content-Type": "application/json",
    }
    payload = build_absence_template_payload(
        to_phone_e164=normalized_phone,
        student_name=student_name,
        class_name=class_name,
        date_str=date_str,
        status_text=status_text,
        template_name=cfg["template_name"],
        language_code=cfg["template_language"],
    )

    last_error = None
    attempts = 0
    for attempt in range(max_retries + 1):
        attempts = attempt
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            if 200 <= resp.status_code < 300:
                data = resp.json()
                msgs = data.get("messages") or []
                wa_id = msgs[0].get("id") if msgs else None
                return {
                    "ok": True,
                    "status": "sent",
                    "wa_message_id": wa_id,
                    "error": None,
                    "retry_count": attempt,
                }

            last_error = _extract_meta_error(resp)
            if resp.status_code not in RETRYABLE_STATUS_CODES or attempt == max_retries:
                break
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = f"નેટવર્ક ભૂલ: {type(exc).__name__}"
            if attempt == max_retries:
                break
        except Exception as exc:
            last_error = f"અણધારી ભૂલ: {exc}"
            break

        if retry_backoff > 0:
            time.sleep(retry_backoff * (2 ** attempt))

    return {
        "ok": False,
        "status": "failed",
        "wa_message_id": None,
        "error": last_error or "Unknown WhatsApp API error",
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
    Identifies absent students from confirmed attendance logs, prevents duplicates,
    respects parental consent and missing numbers, dispatches Meta WhatsApp template
    alerts, and persists notification history.

    Present students (is_present=True) are strictly ignored.
    Never raises exceptions that would interrupt the attendance save workflow.
    """
    from src.database.db import has_sent_notification, create_notification_log

    att_date = attendance_date or datetime.now().strftime("%Y-%m-%d")
    disp_date = date_str or datetime.now().strftime("%d-%m-%Y")
    cfg = get_whatsapp_config()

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
        # Rule: Send messages ONLY for absent students; never notify present students.
        if bool(log.get("is_present", False)):
            continue

        sid = log.get("student_id")
        if sid is None or sid in seen_student_ids:
            continue
        seen_student_ids.add(sid)
        summary["absent_count"] += 1

        stu = student_map.get(sid, {})
        stu_name = stu.get("name") or log.get("student_name") or f"વિદ્યાર્થી {sid}"
        raw_phone = stu.get("parent_whatsapp") or log.get("parent_whatsapp")
        consent = stu.get("whatsapp_consent", True)
        if consent is None:
            consent = True

        dedup_key = f"{sid}_{class_id}_{att_date}"
        preview = format_absence_message_preview(stu_name, class_name, disp_date)

        # Rule: Prevent duplicate notifications for the same student/class/date
        if has_sent_notification(dedup_key):
            summary["duplicate_prevented"] += 1
            summary["results"].append({
                "student_id": sid,
                "student_name": stu_name,
                "status": "duplicate_prevented",
                "error": "આજના દિવસ માટે પહેલેથી જ સૂચના મોકલાયેલ છે",
            })
            continue

        # Rule: Check parental consent
        if not bool(consent):
            entry = {
                "student_id": sid,
                "student_name": stu_name,
                "class_id": class_id,
                "class_name": class_name,
                "teacher_id": teacher_id,
                "session_id": session_id,
                "attendance_date": att_date,
                "dedup_key": dedup_key,
                "recipient_phone": raw_phone,
                "template_name": cfg["template_name"],
                "message_preview": preview,
                "status": "skipped",
                "wa_message_id": None,
                "error_message": "વાલીની WhatsApp સંમતિ આપેલ નથી",
                "retry_count": 0,
            }
            create_notification_log(entry)
            summary["skipped"] += 1
            summary["results"].append(entry)
            continue

        # Rule: Handle missing/invalid phone number gracefully
        is_valid, norm_phone, phone_err = validate_and_normalize_whatsapp(raw_phone)
        if not is_valid:
            entry = {
                "student_id": sid,
                "student_name": stu_name,
                "class_id": class_id,
                "class_name": class_name,
                "teacher_id": teacher_id,
                "session_id": session_id,
                "attendance_date": att_date,
                "dedup_key": dedup_key,
                "recipient_phone": raw_phone,
                "template_name": cfg["template_name"],
                "message_preview": preview,
                "status": "skipped",
                "wa_message_id": None,
                "error_message": phone_err or "વાલીનો WhatsApp નંબર ઉપલબ્ધ નથી",
                "retry_count": 0,
            }
            create_notification_log(entry)
            summary["skipped"] += 1
            summary["results"].append(entry)
            continue

        # Dispatch via Meta Cloud API
        res = send_whatsapp_template_message(
            to_phone_e164=norm_phone,
            student_name=stu_name,
            class_name=class_name,
            date_str=disp_date,
            status_text="Absent (ગેરહાજર)",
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
            "session_id": session_id,
            "attendance_date": att_date,
            "dedup_key": dedup_key,
            "recipient_phone": norm_phone,
            "template_name": cfg["template_name"],
            "message_preview": preview,
            "status": status,
            "wa_message_id": res.get("wa_message_id"),
            "error_message": res.get("error"),
            "retry_count": res.get("retry_count", 0),
        }
        create_notification_log(entry)
        summary[status] = summary.get(status, 0) + 1
        summary["results"].append(entry)

    return summary


def retry_notification_entry(notif_id, teacher_id, max_retries=2, retry_backoff=0.5):
    """
    Retries a previously failed or skipped notification after verifying teacher ownership
    and re-loading the student's latest WhatsApp number & consent.
    """
    from src.database.db import (
        get_notification_by_id,
        has_sent_notification,
        update_notification_log,
        get_class_enrolled_students,
    )

    notif = get_notification_by_id(notif_id)
    if not notif:
        return False, "સૂચના રેકોર્ડ મળ્યો નથી."

    if notif.get("teacher_id") != teacher_id:
        return False, "આ સૂચના ફરી મોકલવાની તમને પરવાનગી નથી."

    if notif.get("status") == "sent":
        return False, "આ સૂચના પહેલેથી જ સફળતાપૂર્વક મોકલાયેલ છે."

    dedup_key = notif.get("dedup_key")
    if dedup_key and has_sent_notification(dedup_key):
        return False, "આ વિદ્યાર્થી માટે આજના દિવસની સૂચના પહેલેથી મોકલાયેલ છે."

    # Fetch freshest student phone & consent
    cid = notif.get("class_id")
    sid = notif.get("student_id")
    enrolled = get_class_enrolled_students(cid) if cid else []
    stu = next((s for s in enrolled if s["student_id"] == sid), {})

    stu_name = stu.get("name") or notif.get("student_name") or f"વિદ્યાર્થી {sid}"
    raw_phone = stu.get("parent_whatsapp") or notif.get("recipient_phone")
    consent = stu.get("whatsapp_consent", True)
    if consent is None:
        consent = True

    if not bool(consent):
        update_notification_log(notif_id, {
            "status": "skipped",
            "error_message": "વાલીની WhatsApp સંમતિ આપેલ નથી",
        })
        return False, "વાલીની WhatsApp સંમતિ આપેલ નથી."

    is_valid, norm_phone, phone_err = validate_and_normalize_whatsapp(raw_phone)
    if not is_valid:
        update_notification_log(notif_id, {
            "status": "skipped",
            "error_message": phone_err,
        })
        return False, phone_err

    att_date = str(notif.get("attendance_date") or datetime.now().strftime("%Y-%m-%d"))
    try:
        disp_date = datetime.strptime(att_date[:10], "%Y-%m-%d").strftime("%d-%m-%Y")
    except Exception:
        disp_date = att_date

    class_name = notif.get("class_name") or "વર્ગ"
    res = send_whatsapp_template_message(
        to_phone_e164=norm_phone,
        student_name=stu_name,
        class_name=class_name,
        date_str=disp_date,
        status_text="Absent (ગેરહાજર)",
        max_retries=max_retries,
        retry_backoff=retry_backoff,
    )

    new_retries = int(notif.get("retry_count") or 0) + 1 + int(res.get("retry_count") or 0)
    update_notification_log(notif_id, {
        "recipient_phone": norm_phone,
        "status": res["status"],
        "wa_message_id": res.get("wa_message_id"),
        "error_message": res.get("error"),
        "retry_count": new_retries,
    })

    if res["ok"]:
        return True, f"{stu_name} ના વાલીને WhatsApp સૂચના સફળતાપૂર્વક મોકલાઈ!"
    return False, res.get("error") or "ફરી પ્રયાસ નિષ્ફળ ગયો."
