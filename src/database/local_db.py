"""
સ્થાનિક ડેટાબેઝ સપોર્ટ (Local SQLite Database Fallback).
જ્યારે Supabase ક્લાઉડ કનેક્ટેડ ન હોય અથવા ઇન્ટરનેટ ન હોય ત્યારે આ ડેટાબેઝ આપોઆપ કાર્ય કરે છે,
જેથી શિક્ષક હંમેશા કોઈપણ સમસ્યા વગર લૉગઇન કરી શકે અને હાજરી પૂરી શકે.
"""

import os
import json
import sqlite3
import bcrypt
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "school_attendance.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS teachers (
        teacher_id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        password TEXT NOT NULL
    )
    """)
    c.execute("""
    CREATE TABLE IF NOT EXISTS students (
        student_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        roll_no TEXT,
        face_embedding TEXT,
        parent_mobile TEXT,
        sms_consent INTEGER DEFAULT 1
    )
    """)
    # Safe column migration for existing SQLite databases
    c.execute("PRAGMA table_info(students)")
    existing_stu_cols = {row[1] for row in c.fetchall()}
    if "parent_mobile" not in existing_stu_cols:
        c.execute("ALTER TABLE students ADD COLUMN parent_mobile TEXT")
        if "parent_whatsapp" in existing_stu_cols:
            c.execute("UPDATE students SET parent_mobile = parent_whatsapp WHERE parent_whatsapp IS NOT NULL")
    if "sms_consent" not in existing_stu_cols:
        c.execute("ALTER TABLE students ADD COLUMN sms_consent INTEGER DEFAULT 1")
        if "whatsapp_consent" in existing_stu_cols:
            c.execute("UPDATE students SET sms_consent = COALESCE(whatsapp_consent, 1)")

    c.execute("""
    CREATE TABLE IF NOT EXISTS classes (
        class_id INTEGER PRIMARY KEY AUTOINCREMENT,
        class_code TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        teacher_id INTEGER
    )
    """)
    c.execute("""
    CREATE TABLE IF NOT EXISTS class_students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        class_id INTEGER NOT NULL,
        roll_no TEXT,
        UNIQUE(student_id, class_id)
    )
    """)
    c.execute("""
    CREATE TABLE IF NOT EXISTS attendance_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        class_id INTEGER NOT NULL,
        timestamp TEXT NOT NULL,
        is_present INTEGER DEFAULT 0
    )
    """)
    c.execute("DROP TABLE IF EXISTS notification_logs")
    c.execute("""
    CREATE TABLE IF NOT EXISTS sms_notification_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        student_name TEXT,
        class_id INTEGER,
        class_name TEXT,
        teacher_id INTEGER,
        attendance_session_id TEXT NOT NULL,
        attendance_date TEXT NOT NULL,
        dedup_key TEXT NOT NULL,
        recipient_mobile TEXT,
        sender_id TEXT,
        route TEXT,
        message_text TEXT,
        message_status TEXT NOT NULL,
        provider_request_id TEXT,
        provider_response TEXT,
        error_message TEXT,
        retry_count INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """)
    c.execute("CREATE INDEX IF NOT EXISTS idx_local_sms_dedup ON sms_notification_logs(dedup_key, message_status)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_local_sms_teacher ON sms_notification_logs(teacher_id, created_at)")
    conn.commit()
    conn.close()


init_db()


# ---------------- TEACHER AUTH ----------------

def hash_pass(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_pass(password, hashed):
    return bcrypt.checkpw(password.encode(), hashed.encode())


def local_check_teacher_exists(username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT teacher_id FROM teachers WHERE username = ?", (username,))
    row = c.fetchone()
    conn.close()
    return row is not None


def local_create_teacher(username, name, password):
    conn = get_connection()
    c = conn.cursor()
    hp = hash_pass(password)
    try:
        c.execute("INSERT INTO teachers (username, name, password) VALUES (?, ?, ?)", (username, name, hp))
        conn.commit()
        tid = c.lastrowid
        conn.close()
        return [{"teacher_id": tid, "username": username, "name": name}]
    except Exception as e:
        conn.close()
        print(f"Error creating local teacher: {e}")
        return []


def local_teacher_login(username, password):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM teachers WHERE username = ?", (username,))
    row = c.fetchone()
    conn.close()
    if row:
        t = dict(row)
        if check_pass(password, t['password']):
            return t
    return None


# ---------------- CLASSES ----------------

def local_upsert_class(class_id, class_code, class_name, teacher_id):
    """Caches a cloud class/subject row locally with its exact ID so JOINs never miss."""
    if not class_id:
        return
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT class_id FROM classes WHERE class_id = ?", (class_id,))
        existing = c.fetchone()
        if existing:
            c.execute(
                "UPDATE classes SET name = ?, teacher_id = ? WHERE class_id = ?",
                (class_name, teacher_id, class_id),
            )
        else:
            code = str(class_code or f"CLS_{class_id}")
            c.execute("SELECT class_id FROM classes WHERE class_code = ?", (code,))
            if c.fetchone():
                code = f"{code}_{class_id}"
            c.execute(
                "INSERT INTO classes (class_id, class_code, name, teacher_id) VALUES (?, ?, ?, ?)",
                (class_id, code, class_name, teacher_id),
            )
        conn.commit()
    except Exception as e:
        print(f"Notice syncing local class: {e}")
    finally:
        conn.close()


def local_create_class(class_code, class_name, teacher_id, class_id=None):
    conn = get_connection()
    c = conn.cursor()
    try:
        if class_id is not None:
            conn.close()
            local_upsert_class(class_id, class_code, class_name, teacher_id)
            return [{"class_id": class_id, "class_code": class_code, "name": class_name, "teacher_id": teacher_id}]
        c.execute("INSERT INTO classes (class_code, name, teacher_id) VALUES (?, ?, ?)",
                  (class_code, class_name, teacher_id))
        conn.commit()
        cid = c.lastrowid
        conn.close()
        return [{"class_id": cid, "class_code": class_code, "name": class_name, "teacher_id": teacher_id}]
    except Exception as e:
        conn.close()
        print(f"Error creating local class: {e}")
        return []


def local_get_teacher_classes(teacher_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM classes WHERE teacher_id = ?", (teacher_id,))
    rows = [dict(r) for r in c.fetchall()]
    for cls in rows:
        cid = cls['class_id']
        c.execute("SELECT COUNT(*) FROM class_students WHERE class_id = ?", (cid,))
        cls['total_students'] = c.fetchone()[0]
        c.execute("SELECT DISTINCT substr(timestamp, 1, 16) FROM attendance_logs WHERE class_id = ?", (cid,))
        cls['total_classes'] = len(c.fetchall())
    conn.close()
    return rows


# ---------------- STUDENTS ----------------

def local_get_all_students():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM students")
    rows = []
    for r in c.fetchall():
        d = dict(r)
        if d.get('face_embedding'):
            try:
                d['face_embedding'] = json.loads(d['face_embedding'])
            except Exception:
                pass
        rows.append(d)
    conn.close()
    return rows


def local_create_student(name, face_embedding=None):
    conn = get_connection()
    c = conn.cursor()
    emb_str = json.dumps(face_embedding) if face_embedding is not None else None
    c.execute("INSERT INTO students (name, face_embedding) VALUES (?, ?)", (name, emb_str))
    conn.commit()
    sid = c.lastrowid
    conn.close()
    return [{'student_id': sid, 'name': name, 'face_embedding': face_embedding}]


def local_update_student_face_embeddings(student_id, embedding_payload):
    conn = get_connection()
    c = conn.cursor()
    emb_str = json.dumps(embedding_payload) if embedding_payload is not None else None
    c.execute("UPDATE students SET face_embedding = ? WHERE student_id = ?", (emb_str, student_id))
    conn.commit()
    conn.close()
    return True


def local_check_roll_no_exists_in_class(class_id, roll_no):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id FROM class_students WHERE class_id = ? AND roll_no = ?", (class_id, str(roll_no).strip()))
    row = c.fetchone()
    conn.close()
    return row is not None


def local_register_student_in_class(
    class_id,
    name,
    roll_no,
    face_embedding,
    student_id=None,
    parent_mobile=None,
    sms_consent=True,
):
    clean_name = str(name).strip()
    clean_roll = str(roll_no).strip()
    consent_int = 1 if sms_consent else 0

    if student_id is None and local_check_roll_no_exists_in_class(class_id, clean_roll):
        return None, f"રોલ નંબર '{clean_roll}' આ વર્ગમાં પહેલેથી જ ફાળવાયેલો છે."

    conn = get_connection()
    c = conn.cursor()
    try:
        emb_str = json.dumps(face_embedding) if face_embedding is not None else None
        if student_id is not None:
            c.execute("SELECT student_id FROM students WHERE student_id = ?", (student_id,))
            if c.fetchone():
                c.execute(
                    """UPDATE students
                       SET name = ?, roll_no = ?, face_embedding = ?,
                           parent_mobile = COALESCE(?, parent_mobile),
                           sms_consent = ?
                       WHERE student_id = ?""",
                    (clean_name, clean_roll, emb_str, parent_mobile, consent_int, student_id),
                )
            else:
                c.execute(
                    """INSERT INTO students
                       (student_id, name, roll_no, face_embedding, parent_mobile, sms_consent)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (student_id, clean_name, clean_roll, emb_str, parent_mobile, consent_int),
                )
            sid = student_id
        else:
            c.execute(
                """INSERT INTO students (name, roll_no, face_embedding, parent_mobile, sms_consent)
                   VALUES (?, ?, ?, ?, ?)""",
                (clean_name, clean_roll, emb_str, parent_mobile, consent_int),
            )
            sid = c.lastrowid

        c.execute(
            "INSERT OR REPLACE INTO class_students (class_id, student_id, roll_no) VALUES (?, ?, ?)",
            (class_id, sid, clean_roll),
        )

        if student_id is None:
            c.execute("SELECT DISTINCT timestamp FROM attendance_logs WHERE class_id = ?", (class_id,))
            past_ts = [r[0] for r in c.fetchall()]
            for ts in past_ts:
                c.execute("INSERT INTO attendance_logs (student_id, class_id, timestamp, is_present) VALUES (?, ?, ?, 0)",
                          (sid, class_id, ts))

        conn.commit()
        conn.close()
        return {
            'student_id': sid,
            'name': clean_name,
            'roll_no': clean_roll,
            'face_embedding': face_embedding,
            'parent_mobile': parent_mobile,
            'sms_consent': bool(consent_int),
        }, None
    except Exception as e:
        conn.close()
        return None, f"વિદ્યાર્થી ઉમેરવામાં ભૂલ: {e}"


def local_get_class_enrolled_students(class_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
    SELECT cs.id as enrollment_id, cs.roll_no as class_roll_no, cs.student_id,
           s.name, s.roll_no as student_roll_no, s.face_embedding,
           s.parent_mobile, s.sms_consent
    FROM class_students cs
    JOIN students s ON cs.student_id = s.student_id
    WHERE cs.class_id = ?
    ORDER BY CAST(cs.roll_no AS INTEGER) ASC, cs.roll_no ASC
    """, (class_id,))
    rows = c.fetchall()
    conn.close()

    from src.utils.embedding_format import parse_embedding_payload, is_legacy_embedding

    results = []
    for r in rows:
        stu_id = r['student_id']
        name = r['name']
        roll_no = r['class_roll_no'] or r['student_roll_no'] or str(stu_id)

        emb_payload = r['face_embedding']
        if emb_payload:
            try:
                emb_payload = json.loads(emb_payload)
            except Exception:
                pass

        if emb_payload is None:
            emb_status = 'missing'
        elif is_legacy_embedding(emb_payload):
            emb_status = 'legacy'
        elif parse_embedding_payload(emb_payload):
            emb_status = 'ok'
        else:
            emb_status = 'invalid'

        consent_raw = r['sms_consent']
        consent = True if consent_raw is None else bool(consent_raw)

        results.append({
            'student_id': stu_id,
            'name': name,
            'roll_no': str(roll_no),
            'has_face': emb_status in ('ok', 'legacy'),
            'embedding_status': emb_status,
            'face_embedding': emb_payload,
            'parent_mobile': r['parent_mobile'],
            'sms_consent': consent,
            'enrollment_id': r['enrollment_id'],
        })
    return results


def local_unenroll_student_from_class(student_id, class_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM class_students WHERE student_id = ? AND class_id = ?", (student_id, class_id))
    conn.commit()
    conn.close()
    return True


def local_update_student_details(student_id, name, roll_no, class_id, parent_mobile=None, sms_consent=None):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT student_id FROM students WHERE student_id = ?", (student_id,))
    if c.fetchone():
        c.execute("UPDATE students SET name = ?, roll_no = ? WHERE student_id = ?", (name, roll_no, student_id))
        if parent_mobile is not None:
            c.execute("UPDATE students SET parent_mobile = ? WHERE student_id = ?", (parent_mobile, student_id))
        if sms_consent is not None:
            c.execute("UPDATE students SET sms_consent = ? WHERE student_id = ?",
                      (1 if sms_consent else 0, student_id))
    else:
        c.execute(
            "INSERT INTO students (student_id, name, roll_no, parent_mobile, sms_consent) VALUES (?, ?, ?, ?, ?)",
            (student_id, name, roll_no, parent_mobile, 1 if (sms_consent is None or sms_consent) else 0),
        )
    if class_id:
        c.execute("UPDATE class_students SET roll_no = ? WHERE student_id = ? AND class_id = ?",
                  (roll_no, student_id, class_id))
    conn.commit()
    conn.close()
    return True


# ---------------- ATTENDANCE ----------------

def local_create_attendance(logs):
    conn = get_connection()
    c = conn.cursor()
    seen = set()
    for l in logs:
        sid = l['student_id']
        cid = l.get('class_id') or l.get('subject_id')
        ts = l.get('timestamp')
        if (sid, ts) in seen:
            continue
        seen.add((sid, ts))
        pres = 1 if l.get('is_present') else 0

        # Ensure student metadata exists locally so history ALWAYS displays name/roll_no
        sname = l.get('student_name')
        sroll = l.get('roll_no')
        if sname:
            c.execute("SELECT student_id FROM students WHERE student_id = ?", (sid,))
            if not c.fetchone():
                c.execute("INSERT INTO students (student_id, name, roll_no) VALUES (?, ?, ?)",
                          (sid, str(sname), str(sroll or sid)))

        c.execute("""
        INSERT INTO attendance_logs (student_id, class_id, timestamp, is_present)
        VALUES (?, ?, ?, ?)
        """, (sid, cid, ts, pres))
    conn.commit()
    conn.close()
    return logs


def local_get_attendance_sessions_for_teacher(teacher_id, known_classes=None):
    known_map = {}
    for kc in (known_classes or []):
        cid = kc.get('class_id') or kc.get('subject_id')
        if cid is not None:
            known_map[int(cid)] = kc.get('name') or 'વર્ગ'

    conn = get_connection()
    c = conn.cursor()
    c.execute("""
    SELECT al.id, al.student_id, al.class_id, al.timestamp, al.is_present,
           s.name as student_name,
           COALESCE(cs.roll_no, s.roll_no) as roll_no,
           cls.name as class_name, cls.teacher_id as cls_teacher_id
    FROM attendance_logs al
    LEFT JOIN classes cls ON al.class_id = cls.class_id
    LEFT JOIN students s ON al.student_id = s.student_id
    LEFT JOIN class_students cs ON (al.student_id = cs.student_id AND al.class_id = cs.class_id)
    ORDER BY al.timestamp DESC
    """)
    rows = c.fetchall()
    conn.close()

    from src.database.db import parse_class_and_division, get_division_letter

    sessions_map = {}
    for r in rows:
        cid = r['class_id']
        cls_tid = r['cls_teacher_id']
        # Include log if its class belongs to this teacher locally OR in known_classes
        if cls_tid != teacher_id and (cid not in known_map):
            continue

        ts = r['timestamp'] or ''
        if not ts:
            continue
        ts_key = ts[:16]
        session_id = f"{cid}_{ts_key}"

        if session_id not in sessions_map:
            c_name = r['class_name'] or known_map.get(cid) or 'વર્ગ'
            std, div = parse_class_and_division(c_name)
            div_letter = get_division_letter(div)

            parsed_date = "આજે"
            parsed_time = "તાસ"
            try:
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                parsed_date = dt.strftime("%d-%m-%Y")
                parsed_time = dt.strftime("%I:%M %p")
            except Exception:
                try:
                    dt = datetime.strptime(ts[:19], "%Y-%m-%d %H:%M:%S")
                    parsed_date = dt.strftime("%d-%m-%Y")
                    parsed_time = dt.strftime("%I:%M %p")
                except Exception:
                    pass

            sessions_map[session_id] = {
                'session_id': session_id,
                'class_id': cid,
                'class_name': c_name,
                'standard': std,
                'division': div,
                'division_letter': div_letter,
                'ts_key': ts_key,
                'timestamp_raw': ts,
                'date_str': parsed_date,
                'time_str': parsed_time,
                'present_count': 0,
                'total_count': 0,
                'logs': [],
            }

        s_obj = sessions_map[session_id]
        is_pres = bool(r['is_present'])
        s_obj['total_count'] += 1
        if is_pres:
            s_obj['present_count'] += 1

        s_obj['logs'].append({
            'student_id': r['student_id'],
            'student_name': r['student_name'] or f"વિદ્યાર્થી {r['student_id']}",
            'roll_no': r['roll_no'] or str(r['student_id']),
            'is_present': is_pres,
        })

    return sorted(list(sessions_map.values()), key=lambda x: x['timestamp_raw'], reverse=True)


def local_delete_attendance_session(class_id, ts_key):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM attendance_logs WHERE class_id = ? AND timestamp LIKE ?", (class_id, f"{ts_key}%"))
    conn.commit()
    conn.close()
    return True


# ---------------- SMS NOTIFICATION LOGS ----------------

def local_has_sent_sms_notification(dedup_key):
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        "SELECT id FROM sms_notification_logs WHERE dedup_key = ? AND message_status = 'sent' LIMIT 1",
        (dedup_key,),
    )
    row = c.fetchone()
    conn.close()
    return row is not None


def local_create_sms_notification_log(entry, notif_id=None):
    now_iso = datetime.now().isoformat()
    resp_raw = entry.get('provider_response')
    resp_str = json.dumps(resp_raw) if isinstance(resp_raw, (dict, list)) else resp_raw

    conn = get_connection()
    c = conn.cursor()
    try:
        if notif_id is not None:
            c.execute("""
            INSERT OR REPLACE INTO sms_notification_logs (
                id, student_id, student_name, class_id, class_name, teacher_id,
                attendance_session_id, attendance_date, dedup_key, recipient_mobile,
                sender_id, route, message_text, message_status, provider_request_id,
                provider_response, error_message, retry_count, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                notif_id,
                entry.get('student_id'),
                entry.get('student_name'),
                entry.get('class_id'),
                entry.get('class_name'),
                entry.get('teacher_id'),
                entry.get('attendance_session_id'),
                entry.get('attendance_date'),
                entry.get('dedup_key'),
                entry.get('recipient_mobile'),
                entry.get('sender_id'),
                entry.get('route'),
                entry.get('message_text'),
                entry.get('message_status', 'pending'),
                entry.get('provider_request_id'),
                resp_str,
                entry.get('error_message'),
                int(entry.get('retry_count') or 0),
                entry.get('created_at') or now_iso,
                now_iso,
            ))
            rid = notif_id
        else:
            c.execute("""
            INSERT INTO sms_notification_logs (
                student_id, student_name, class_id, class_name, teacher_id,
                attendance_session_id, attendance_date, dedup_key, recipient_mobile,
                sender_id, route, message_text, message_status, provider_request_id,
                provider_response, error_message, retry_count, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                entry.get('student_id'),
                entry.get('student_name'),
                entry.get('class_id'),
                entry.get('class_name'),
                entry.get('teacher_id'),
                entry.get('attendance_session_id'),
                entry.get('attendance_date'),
                entry.get('dedup_key'),
                entry.get('recipient_mobile'),
                entry.get('sender_id'),
                entry.get('route'),
                entry.get('message_text'),
                entry.get('message_status', 'pending'),
                entry.get('provider_request_id'),
                resp_str,
                entry.get('error_message'),
                int(entry.get('retry_count') or 0),
                entry.get('created_at') or now_iso,
                now_iso,
            ))
            rid = c.lastrowid
        conn.commit()
        return rid
    finally:
        conn.close()


def local_update_sms_notification_log(notif_id, updates):
    if not notif_id or not updates:
        return False
    allowed = {
        'recipient_mobile', 'message_text', 'message_status',
        'provider_request_id', 'provider_response', 'error_message', 'retry_count'
    }
    fields = []
    for k, v in updates.items():
        if k not in allowed:
            continue
        if k == 'provider_response' and isinstance(v, (dict, list)):
            v = json.dumps(v)
        fields.append((k, v))
    if not fields:
        return False
    fields.append(('updated_at', datetime.now().isoformat()))
    set_clause = ", ".join(f"{k} = ?" for k, _ in fields)
    values = [v for _, v in fields] + [notif_id]
    conn = get_connection()
    c = conn.cursor()
    c.execute(f"UPDATE sms_notification_logs SET {set_clause} WHERE id = ?", values)
    conn.commit()
    conn.close()
    return True


def _decode_provider_resp(row_dict):
    pr = row_dict.get('provider_response')
    if isinstance(pr, str) and pr.strip():
        try:
            row_dict['provider_response'] = json.loads(pr)
        except Exception:
            pass
    return row_dict


def local_get_sms_notification_by_id(notif_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM sms_notification_logs WHERE id = ?", (notif_id,))
    row = c.fetchone()
    conn.close()
    return _decode_provider_resp(dict(row)) if row else None


def local_get_sms_notifications_for_teacher(teacher_id, status_filter=None, class_id=None):
    conn = get_connection()
    c = conn.cursor()
    query = """
    SELECT n.*, COALESCE(n.student_name, s.name) AS resolved_student_name,
           COALESCE(n.class_name, cls.name) AS resolved_class_name
    FROM sms_notification_logs n
    LEFT JOIN students s ON n.student_id = s.student_id
    LEFT JOIN classes cls ON n.class_id = cls.class_id
    WHERE n.teacher_id = ?
    """
    params = [teacher_id]
    if status_filter and status_filter != "all":
        query += " AND n.message_status = ?"
        params.append(status_filter)
    if class_id is not None:
        query += " AND n.class_id = ?"
        params.append(class_id)
    query += " ORDER BY n.created_at DESC, n.id DESC"
    c.execute(query, params)
    rows = [_decode_provider_resp(dict(r)) for r in c.fetchall()]
    conn.close()
    for r in rows:
        r['student_name'] = r.pop('resolved_student_name', None) or r.get('student_name') or f"વિદ્યાર્થી {r.get('student_id')}"
        r['class_name'] = r.pop('resolved_class_name', None) or r.get('class_name') or 'વર્ગ'
    return rows

