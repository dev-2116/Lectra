from datetime import datetime
from src.database.config import supabase
from src.utils.embedding_format import parse_embedding_payload, is_legacy_embedding
import src.database.local_db as ldb
import bcrypt


def hash_pass(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_pass(password, hashed):
    return bcrypt.checkpw(password.encode(), hashed.encode())


def get_database_status():
    """Returns 'cloud' if Supabase is connected and reachable, else 'local'."""
    if not supabase:
        return 'local'
    try:
        supabase.table('teachers').select('teacher_id').limit(1).execute()
        return 'cloud'
    except Exception:
        return 'local'


def check_teacher_exists(username):
    if supabase:
        try:
            response = supabase.table('teachers').select('username').eq('username', username).execute()
            if response.data and len(response.data) > 0:
                return True
        except Exception as e:
            print(f"Notice: Supabase check_teacher_exists fallback: {e}")
    return ldb.local_check_teacher_exists(username)


def create_teacher(username, name, password):
    res = []
    if supabase:
        try:
            data = {'username': username, 'password': hash_pass(password), 'name': name}
            response = supabase.table('teachers').insert(data).execute()
            res = response.data or []
        except Exception as e:
            print(f"Notice: Supabase create_teacher fallback: {e}")
    local_res = ldb.local_create_teacher(username, name, password)
    return res or local_res


def teacher_login(username, password):
    if supabase:
        try:
            response = supabase.table('teachers').select('*').eq('username', username).execute()
            if response.data:
                teacher = response.data[0]
                if check_pass(password, teacher['password']):
                    return teacher
        except Exception as e:
            print(f"Notice: Supabase teacher_login fallback: {e}")
    return ldb.local_teacher_login(username, password)


def get_all_students():
    if supabase:
        try:
            response = supabase.table('students').select('*').execute()
            if response.data:
                return response.data
        except Exception as e:
            print(f"Error fetching students from Supabase: {e}")
    return ldb.local_get_all_students()


def create_student(name, face_embedding=None):
    """Creates a student. face_embedding is the JSONB payload produced by
    build_embedding_payload() (512D ArcFace) or None for a face-less record."""
    res = []
    if supabase:
        try:
            data = {'name': name, 'face_embedding': face_embedding}
            response = supabase.table('students').insert(data).execute()
            res = response.data or []
        except Exception as e:
            print(f"Notice creating student in Supabase: {e}")
    local_res = ldb.local_create_student(name, face_embedding)
    return res or local_res


def update_student_face_embeddings(student_id, embedding_payload):
    """Re-enrolls a student's face with a new 512D embedding payload (JSONB)."""
    if not student_id:
        return False
    if supabase:
        try:
            supabase.table('students').update({'face_embedding': embedding_payload}).eq('student_id', student_id).execute()
        except Exception as e:
            print(f"Error updating student face embeddings in Supabase: {e}")
    ldb.local_update_student_face_embeddings(student_id, embedding_payload)
    return True


# ================= CLASS MANAGEMENT =================

def _normalize_class_row(row):
    """Ensures row has class_id and class_code regardless of table schema."""
    if not isinstance(row, dict):
        return row
    item = dict(row)
    if 'class_id' not in item and 'subject_id' in item:
        item['class_id'] = item['subject_id']
    if 'subject_id' not in item and 'class_id' in item:
        item['subject_id'] = item['class_id']
    if 'class_code' not in item and 'subject_code' in item:
        item['class_code'] = item['subject_code']
    if 'subject_code' not in item and 'class_code' in item:
        item['subject_code'] = item['class_code']
    return item


def create_class(class_code, class_name, teacher_id):
    """Creates a new class for a teacher (only Class Name & Class Code)."""
    res = []
    if supabase:
        try:
            data = {"class_code": class_code, "name": class_name, "teacher_id": teacher_id}
            response = supabase.table('classes').insert(data).execute()
            res = [_normalize_class_row(c) for c in (response.data or [])]
        except Exception:
            try:
                legacy_data = {"subject_code": class_code, "name": class_name, "section": "", "teacher_id": teacher_id}
                response = supabase.table('subjects').insert(legacy_data).execute()
                res = [_normalize_class_row(c) for c in (response.data or [])]
            except Exception as e:
                print(f"Notice creating class in Supabase: {e}")
    cloud_id = res[0].get('class_id') if res else None
    local_res = ldb.local_create_class(class_code, class_name, teacher_id, class_id=cloud_id)
    return res or local_res


def get_teacher_classes(teacher_id):
    """Fetches all classes owned by a teacher with enrolled student and session counts."""
    if not teacher_id:
        return []

    if supabase:
        queries = [
            ('classes', '*,class_students(count),attendance_logs(timestamp)', 'class_students'),
            ('subjects', '*,subject_students(count),attendance_logs(timestamp)', 'subject_students'),
        ]
        for table, sel, enroll_key in queries:
            try:
                response = supabase.table(table).select(sel).eq('teacher_id', teacher_id).execute()
                classes = [_normalize_class_row(c) for c in (response.data or [])]
                for c in classes:
                    c['total_students'] = (
                        c.get(enroll_key, [{}])[0].get('count', 0)
                        if c.get(enroll_key)
                        else 0
                    )
                    attendance = c.get('attendance_logs', [])
                    unique_sessions = len(
                        set(log.get('timestamp', '')[:16] for log in attendance if log.get('timestamp'))
                    )
                    c['total_classes'] = unique_sessions
                    c.pop(enroll_key, None)
                    c.pop('attendance_logs', None)
                    ldb.local_upsert_class(c.get('class_id'), c.get('class_code'), c.get('name'), teacher_id)
                if classes:
                    return classes
            except Exception:
                continue

    return ldb.local_get_teacher_classes(teacher_id)


def enroll_student_to_class(student_id, class_id):
    """Enrolls a student in a class."""
    res_data = []
    if supabase:
        for table, payload in [
            ('class_students', {'student_id': student_id, 'class_id': class_id}),
            ('subject_students', {'student_id': student_id, 'subject_id': class_id}),
        ]:
            try:
                res = supabase.table(table).insert(payload).execute()
                res_data = res.data or []
                break
            except Exception:
                continue
    return res_data


def sync_student_past_attendance(student_id):
    """Ensures past class sessions before joining are marked as Absent."""
    if not supabase:
        return
    try:
        enrolled_res = None
        id_field = 'class_id'
        try:
            enrolled_res = supabase.table('class_students').select('class_id').eq('student_id', student_id).execute()
        except Exception:
            enrolled_res = supabase.table('subject_students').select('subject_id').eq('student_id', student_id).execute()
            id_field = 'subject_id'

        for item in (enrolled_res.data or []):
            cid = item.get('class_id') or item.get('subject_id')
            past_logs = None
            try:
                past_logs = supabase.table('attendance_logs').select('timestamp').eq(id_field, cid).execute()
            except Exception:
                other_field = 'subject_id' if id_field == 'class_id' else 'class_id'
                past_logs = supabase.table('attendance_logs').select('timestamp').eq(other_field, cid).execute()

            if not past_logs or not past_logs.data:
                continue

            unique_ts = set(l['timestamp'] for l in past_logs.data if l.get('timestamp'))

            try:
                student_logs = (
                    supabase.table('attendance_logs')
                    .select('timestamp')
                    .eq(id_field, cid)
                    .eq('student_id', student_id)
                    .execute()
                )
            except Exception:
                other_field = 'subject_id' if id_field == 'class_id' else 'class_id'
                student_logs = (
                    supabase.table('attendance_logs')
                    .select('timestamp')
                    .eq(other_field, cid)
                    .eq('student_id', student_id)
                    .execute()
                )

            logged_ts = set(l['timestamp'] for l in (student_logs.data or []))
            missing_ts = unique_ts - logged_ts

            if missing_ts:
                try:
                    absent_entries = [
                        {'student_id': student_id, id_field: cid, 'timestamp': ts, 'is_present': False}
                        for ts in missing_ts
                    ]
                    supabase.table('attendance_logs').insert(absent_entries).execute()
                except Exception:
                    other_field = 'subject_id' if id_field == 'class_id' else 'class_id'
                    absent_entries = [
                        {'student_id': student_id, other_field: cid, 'timestamp': ts, 'is_present': False}
                        for ts in missing_ts
                    ]
                    supabase.table('attendance_logs').insert(absent_entries).execute()
    except Exception as e:
        print(f"Error syncing student past attendance: {e}")


def check_roll_no_exists_in_class(class_id, roll_no):
    """Checks if a roll number is already taken in the specified class."""
    if not roll_no:
        return False
    target = str(roll_no).strip().lower()
    if supabase:
        for table, id_col in [('class_students', 'class_id'), ('subject_students', 'subject_id')]:
            try:
                res = supabase.table(table).select('id,roll_no,students(roll_no)').eq(id_col, class_id).execute()
                for row in (res.data or []):
                    assigned = row.get('roll_no') or (row.get('students') or {}).get('roll_no')
                    if assigned and str(assigned).strip().lower() == target:
                        return True
            except Exception:
                continue
    return ldb.local_check_roll_no_exists_in_class(class_id, roll_no)


def register_student_in_class(
    class_id,
    name,
    roll_no,
    face_embedding,
    parent_whatsapp=None,
    whatsapp_consent=True,
):
    """
    Registers a new student with face embedding, name, unique roll number,
    mandatory parent WhatsApp number, and parental consent.
    Supports both modern (classes/class_students) and legacy (subjects/subject_students)
    Supabase schemas and mirrors to local SQLite.
    """
    clean_name = str(name).strip()
    clean_roll = str(roll_no).strip()
    clean_phone = str(parent_whatsapp).strip() if parent_whatsapp else None
    consent_bool = bool(whatsapp_consent)

    if check_roll_no_exists_in_class(class_id, clean_roll):
        return None, f"રોલ નંબર '{clean_roll}' આ વર્ગમાં પહેલેથી જ ફાળવાયેલો છે."

    student_data = None
    if supabase:
        try:
            candidate_payloads = [
                {
                    'name': clean_name,
                    'roll_no': clean_roll,
                    'face_embedding': face_embedding,
                    'parent_whatsapp': clean_phone,
                    'whatsapp_consent': consent_bool,
                },
                {
                    'name': clean_name,
                    'face_embedding': face_embedding,
                    'parent_whatsapp': clean_phone,
                    'whatsapp_consent': consent_bool,
                },
                {'name': clean_name, 'roll_no': clean_roll, 'face_embedding': face_embedding},
                {'name': clean_name, 'face_embedding': face_embedding},
            ]
            for s_data in candidate_payloads:
                try:
                    res = supabase.table('students').insert(s_data).execute()
                    if res.data:
                        student_data = res.data[0]
                        break
                except Exception:
                    continue

            if student_data:
                student_id = student_data.get('student_id')
                for table, payload in [
                    ('class_students', {'class_id': class_id, 'student_id': student_id, 'roll_no': clean_roll}),
                    ('class_students', {'class_id': class_id, 'student_id': student_id}),
                    ('subject_students', {'subject_id': class_id, 'student_id': student_id, 'roll_no': clean_roll}),
                    ('subject_students', {'subject_id': class_id, 'student_id': student_id}),
                ]:
                    try:
                        supabase.table(table).insert(payload).execute()
                        break
                    except Exception:
                        continue

                try:
                    sync_student_past_attendance(student_id)
                except Exception:
                    pass

                ldb.local_register_student_in_class(
                    class_id,
                    clean_name,
                    clean_roll,
                    face_embedding,
                    student_id=student_id,
                    parent_whatsapp=clean_phone,
                    whatsapp_consent=consent_bool,
                )
                return student_data, None
        except Exception as e:
            print(f"Notice registering student in Supabase: {e}")

    return ldb.local_register_student_in_class(
        class_id,
        clean_name,
        clean_roll,
        face_embedding,
        parent_whatsapp=clean_phone,
        whatsapp_consent=consent_bool,
    )


def _format_enrolled_student(
    stu_id,
    name,
    roll_no,
    emb_payload,
    enrollment_id,
    parent_whatsapp=None,
    whatsapp_consent=True,
):
    if emb_payload is None:
        emb_status = 'missing'
    elif is_legacy_embedding(emb_payload):
        emb_status = 'legacy'
    elif parse_embedding_payload(emb_payload):
        emb_status = 'ok'
    else:
        emb_status = 'invalid'

    return {
        'student_id': stu_id,
        'name': name,
        'roll_no': str(roll_no),
        'has_face': emb_status in ('ok', 'legacy'),
        'embedding_status': emb_status,
        'face_embedding': emb_payload,
        'parent_whatsapp': parent_whatsapp,
        'whatsapp_consent': True if whatsapp_consent is None else bool(whatsapp_consent),
        'enrollment_id': enrollment_id,
    }


def get_class_enrolled_students(class_id):
    """
    Fetches all enrolled students for a class, merging cloud and local enrollments
    while keeping roll_no and parent_whatsapp accurate even on legacy Supabase schemas.
    """
    local_students = ldb.local_get_class_enrolled_students(class_id)
    local_by_id = {s['student_id']: s for s in local_students}

    if supabase:
        data_rows = []
        for table, id_col in [('class_students', 'class_id'), ('subject_students', 'subject_id')]:
            try:
                res = supabase.table(table).select('*,students(*)').eq(id_col, class_id).execute()
                data_rows = res.data or []
                if data_rows:
                    break
            except Exception:
                continue

        if data_rows:
            results = []
            seen_ids = set()
            for r in data_rows:
                student = r.get('students') or {}
                stu_id = student.get('student_id') or r.get('student_id')
                seen_ids.add(stu_id)
                name = student.get('name', 'Unknown')
                local_match = local_by_id.get(stu_id, {})
                roll_no = r.get('roll_no') or student.get('roll_no') or local_match.get('roll_no') or str(stu_id)
                parent_wa = student.get('parent_whatsapp') or local_match.get('parent_whatsapp')
                if 'whatsapp_consent' in student and student.get('whatsapp_consent') is not None:
                    consent = bool(student.get('whatsapp_consent'))
                else:
                    consent = local_match.get('whatsapp_consent', True)
                results.append(_format_enrolled_student(
                    stu_id,
                    name,
                    roll_no,
                    student.get('face_embedding'),
                    r.get('id'),
                    parent_whatsapp=parent_wa,
                    whatsapp_consent=consent,
                ))

            # Include any local-only enrolled students for this class
            for ls in local_students:
                if ls['student_id'] not in seen_ids:
                    results.append(ls)

            def sort_key(s):
                r_val = s['roll_no']
                try:
                    return (0, int(r_val))
                except (ValueError, TypeError):
                    return (1, str(r_val))

            results.sort(key=sort_key)
            return results

    return local_students


def unenroll_student_from_class(student_id, class_id):
    if supabase:
        for table, id_col in [('class_students', 'class_id'), ('subject_students', 'subject_id')]:
            try:
                supabase.table(table).delete().eq('student_id', student_id).eq(id_col, class_id).execute()
            except Exception:
                pass
    ldb.local_unenroll_student_from_class(student_id, class_id)
    return True


def create_attendance(logs):
    """
    Inserts attendance logs into Supabase (supporting both class_id and legacy subject_id)
    and always persists to local SQLite so attendance history is never lost.
    """
    if not logs:
        return []

    logs_class = []
    logs_subject = []
    seen_students = set()

    for l in logs:
        sid = l.get('student_id')
        if sid in seen_students:
            continue
        seen_students.add(sid)
        cid = l.get('class_id') or l.get('subject_id')
        ts = l.get('timestamp')
        present = bool(l.get('is_present', False))

        logs_class.append({
            'student_id': sid,
            'class_id': cid,
            'timestamp': ts,
            'is_present': present,
        })
        logs_subject.append({
            'student_id': sid,
            'subject_id': cid,
            'timestamp': ts,
            'is_present': present,
        })

    if supabase:
        for variant in (logs_class, logs_subject):
            try:
                supabase.table('attendance_logs').insert(variant).execute()
                break
            except Exception as e:
                print(f"Notice inserting attendance to Supabase: {e}")

    ldb.local_create_attendance(logs)
    return logs


def get_attendance_for_teacher(teacher_id):
    """Fetches attendance logs for all classes belonging to a teacher."""
    if not supabase:
        return []

    queries = [
        ('classes.teacher_id', '*,classes!inner(teacher_id,name),students(name,roll_no)'),
        ('classes.teacher_id', '*,classes!inner(teacher_id,name),students(name)'),
        ('subjects.teacher_id', '*,subjects!inner(teacher_id,name),students(name,roll_no)'),
        ('subjects.teacher_id', '*,subjects!inner(teacher_id,name),students(name)'),
    ]
    for filter_col, select_expr in queries:
        try:
            response = supabase.table('attendance_logs').select(select_expr).eq(filter_col, teacher_id).execute()
            if response.data is not None:
                return response.data
        except Exception:
            continue
    return []


def parse_class_and_division(class_name):
    """
    Parses class name into standard/class and division.
    e.g. 'ધોરણ 1 — વર્ગ અ' -> ('ધોરણ 1', 'વર્ગ અ')
         'Class 10 - Division A' -> ('Class 10', 'Division A')
    """
    if not class_name:
        return ("ધોરણ 1", "વર્ગ અ")

    clean = str(class_name).strip()
    if " — " in clean:
        parts = clean.split(" — ", 1)
        return (parts[0].strip(), parts[1].strip())
    elif " - Division " in clean:
        parts = clean.split(" - Division ", 1)
        return (parts[0].strip(), f"વર્ગ {parts[1].strip()}")
    elif " - " in clean:
        parts = clean.split(" - ", 1)
        return (parts[0].strip(), parts[1].strip())
    elif "-" in clean and len(clean.split("-")) == 2:
        parts = clean.split("-")
        return (parts[0].strip(), parts[1].strip())
    else:
        return (clean, "વર્ગ અ")


def get_division_letter(division_str):
    """Extracts division letter/code e.g. 'અ', 'A'."""
    if not division_str:
        return "અ"
    clean = str(division_str).replace("Division", "").replace("વર્ગ", "").replace("વિભાગ", "").strip()
    return clean if clean else "અ"


def get_all_students_for_teacher(teacher_id):
    """
    Fetches all enrolled students across all classes owned by a teacher.
    """
    if not teacher_id:
        return []

    classes = get_teacher_classes(teacher_id)
    all_students = []
    seen = set()

    for c in classes:
        cid = c.get('class_id')
        cname = c.get('name', 'વર્ગ')
        std, div = parse_class_and_division(cname)
        div_letter = get_division_letter(div)
        std_num = std.replace('Class', '').strip()
        class_badge = f"{std_num}-{div_letter}" if std_num else f"{std}-{div_letter}"

        enrolled = get_class_enrolled_students(cid)
        for s in enrolled:
            key = (s['student_id'], cid)
            if key not in seen:
                seen.add(key)
                all_students.append({
                    'student_id': s['student_id'],
                    'name': s['name'],
                    'roll_no': str(s['roll_no']),
                    'class_id': cid,
                    'class_name': cname,
                    'standard': std,
                    'division': div,
                    'division_letter': div_letter,
                    'class_badge': class_badge,
                    'has_face': bool(s.get('has_face')),
                    'embedding_status': s.get('embedding_status', 'missing'),
                    'parent_whatsapp': s.get('parent_whatsapp'),
                    'whatsapp_consent': s.get('whatsapp_consent', True),
                    'enrollment_id': s.get('enrollment_id')
                })

    def sort_key(st):
        try:
            return (st['class_badge'], int(st['roll_no']))
        except Exception:
            return (st['class_badge'], str(st['roll_no']))

    all_students.sort(key=sort_key)
    return all_students


def _parse_session_dt(ts):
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
    return parsed_date, parsed_time


def get_attendance_sessions_for_teacher(teacher_id):
    """
    Aggregates attendance logs into structured sessions grouped by class_id and timestamp.
    Combines Supabase (classes or subjects schema) with local SQLite sessions so
    attendance history is always preserved and visible.
    """
    if not teacher_id:
        return []

    teacher_classes = get_teacher_classes(teacher_id)
    sessions_map = {}

    if supabase:
        try:
            logs = get_attendance_for_teacher(teacher_id)
            local_rolls_cache = {}
            for r in (logs or []):
                c_data = r.get('classes') or r.get('subjects') or {}
                cid = r.get('class_id') or r.get('subject_id') or c_data.get('class_id') or c_data.get('subject_id')
                ts = str(r.get('timestamp') or '')
                if not ts or cid is None:
                    continue

                ts_key = ts[:16]
                session_id = f"{cid}_{ts_key}"

                if session_id not in sessions_map:
                    c_name = c_data.get('name', 'વર્ગ')
                    std, div = parse_class_and_division(c_name)
                    div_letter = get_division_letter(div)
                    parsed_date, parsed_time = _parse_session_dt(ts)

                    sessions_map[session_id] = {
                        'session_id': session_id,
                        'class_id': cid,
                        'class_name': c_name,
                        'standard': std,
                        'division': div,
                        'division_letter': div_letter,
                        'timestamp_raw': ts,
                        'ts_key': ts_key,
                        'date_str': parsed_date,
                        'time_str': parsed_time,
                        'present_count': 0,
                        'total_count': 0,
                        'logs': []
                    }

                is_pres = bool(r.get('is_present', False))
                if is_pres:
                    sessions_map[session_id]['present_count'] += 1
                sessions_map[session_id]['total_count'] += 1

                if cid not in local_rolls_cache:
                    local_rolls_cache[cid] = {
                        s['student_id']: s['roll_no']
                        for s in ldb.local_get_class_enrolled_students(cid)
                    }

                student = r.get('students') or {}
                stu_id = r.get('student_id')
                roll_no = student.get('roll_no') or local_rolls_cache[cid].get(stu_id) or str(stu_id)
                sessions_map[session_id]['logs'].append({
                    'student_id': stu_id,
                    'student_name': student.get('name', f"વિદ્યાર્થી {stu_id}"),
                    'roll_no': roll_no,
                    'is_present': is_pres,
                    'timestamp': ts
                })
        except Exception as e:
            print(f"Notice fetching attendance from Supabase: {e}")

    # Merge any local-only sessions (e.g. saved offline or when Supabase schema rejected)
    local_sessions = ldb.local_get_attendance_sessions_for_teacher(teacher_id, known_classes=teacher_classes)
    for ls in local_sessions:
        sid = ls['session_id']
        if sid not in sessions_map:
            sessions_map[sid] = ls

    result = list(sessions_map.values())
    result.sort(key=lambda x: x['timestamp_raw'], reverse=True)
    return result


def delete_attendance_session(class_id, ts_key):
    """
    Deletes all attendance logs matching a specific class and timestamp key
    from both Supabase (class_id and subject_id) and local SQLite.
    """
    if not class_id or not ts_key:
        return False
    if supabase:
        start_ts = f"{ts_key}:00"
        end_ts = f"{ts_key}:59.999999"
        for id_col in ('class_id', 'subject_id'):
            try:
                supabase.table('attendance_logs').delete().eq(id_col, class_id).gte('timestamp', start_ts).lte('timestamp', end_ts).execute()
                break
            except Exception:
                try:
                    supabase.table('attendance_logs').delete().eq(id_col, class_id).like('timestamp', f"{ts_key}%").execute()
                    break
                except Exception:
                    continue
    ldb.local_delete_attendance_session(class_id, ts_key)
    return True


def update_student_details(
    student_id,
    name=None,
    roll_no=None,
    class_id=None,
    parent_whatsapp=None,
    whatsapp_consent=None,
    teacher_id=None,
):
    """
    Updates student's name, roll number, and/or parent WhatsApp number & consent
    across Supabase and local SQLite.
    When teacher_id and class_id are provided, enforces class ownership authorization.
    """
    if not student_id:
        return False

    if teacher_id is not None and class_id is not None:
        owned_ids = {c.get('class_id') for c in get_teacher_classes(teacher_id)}
        if class_id not in owned_ids:
            return False

    if supabase:
        try:
            stu_updates = {}
            if name:
                stu_updates['name'] = str(name).strip()
            if parent_whatsapp is not None:
                stu_updates['parent_whatsapp'] = str(parent_whatsapp).strip() or None
            if whatsapp_consent is not None:
                stu_updates['whatsapp_consent'] = bool(whatsapp_consent)

            if stu_updates:
                try:
                    supabase.table('students').update(stu_updates).eq('student_id', student_id).execute()
                except Exception:
                    if 'name' in stu_updates:
                        try:
                            supabase.table('students').update({'name': stu_updates['name']}).eq('student_id', student_id).execute()
                        except Exception:
                            pass

            if roll_no and class_id:
                for table, id_col in [('class_students', 'class_id'), ('subject_students', 'subject_id')]:
                    try:
                        supabase.table(table).update({'roll_no': str(roll_no).strip()}).eq('student_id', student_id).eq(id_col, class_id).execute()
                    except Exception:
                        pass
                try:
                    supabase.table('students').update({'roll_no': str(roll_no).strip()}).eq('student_id', student_id).execute()
                except Exception:
                    pass
        except Exception:
            pass

    ldb.local_update_student_details(
        student_id,
        name or '',
        roll_no or '',
        class_id or 0,
        parent_whatsapp=parent_whatsapp,
        whatsapp_consent=whatsapp_consent,
    )
    return True


# ================= WHATSAPP NOTIFICATION LOGS =================

def has_sent_notification(dedup_key):
    """Returns True if a 'sent' notification already exists for dedup_key (student_class_date)."""
    if not dedup_key:
        return False
    if supabase:
        try:
            res = (
                supabase.table('notification_logs')
                .select('id')
                .eq('dedup_key', dedup_key)
                .eq('status', 'sent')
                .limit(1)
                .execute()
            )
            if res.data and len(res.data) > 0:
                return True
        except Exception:
            pass
    return ldb.local_has_sent_notification(dedup_key)


def create_notification_log(entry):
    """Stores a notification delivery record in Supabase (if migrated) and local SQLite."""
    cloud_id = None
    if supabase:
        try:
            payload = {
                'student_id': entry.get('student_id'),
                'class_id': entry.get('class_id'),
                'subject_id': entry.get('class_id'),
                'teacher_id': entry.get('teacher_id'),
                'session_id': entry.get('session_id'),
                'attendance_date': entry.get('attendance_date'),
                'dedup_key': entry.get('dedup_key'),
                'recipient_phone': entry.get('recipient_phone'),
                'template_name': entry.get('template_name'),
                'message_preview': entry.get('message_preview'),
                'status': entry.get('status', 'pending'),
                'wa_message_id': entry.get('wa_message_id'),
                'error_message': entry.get('error_message'),
                'retry_count': int(entry.get('retry_count') or 0),
            }
            res = supabase.table('notification_logs').insert(payload).execute()
            if res.data:
                cloud_id = res.data[0].get('id')
        except Exception as e:
            print(f"Notice saving notification_log to Supabase: {e}")

    return ldb.local_create_notification_log(entry, notif_id=cloud_id)


def update_notification_log(notif_id, updates):
    """Updates notification status / message ID / retry count in Supabase and local SQLite."""
    if not notif_id or not updates:
        return False
    if supabase:
        try:
            cloud_updates = dict(updates)
            cloud_updates['updated_at'] = datetime.now().isoformat()
            supabase.table('notification_logs').update(cloud_updates).eq('id', notif_id).execute()
        except Exception:
            pass
    return ldb.local_update_notification_log(notif_id, updates)


def get_notification_by_id(notif_id):
    if not notif_id:
        return None
    if supabase:
        try:
            res = supabase.table('notification_logs').select('*,students(name)').eq('id', notif_id).limit(1).execute()
            if res.data:
                row = dict(res.data[0])
                stu = row.pop('students', None) or {}
                if stu.get('name') and not row.get('student_name'):
                    row['student_name'] = stu['name']
                return row
        except Exception:
            pass
    return ldb.local_get_notification_by_id(notif_id)


def get_notifications_for_teacher(teacher_id, status_filter=None, class_id=None):
    """Fetches notification history for a teacher, merging Supabase and local SQLite."""
    if not teacher_id:
        return []

    rows_by_id = {}
    local_rows = ldb.local_get_notifications_for_teacher(
        teacher_id, status_filter=status_filter, class_id=class_id
    )
    for r in local_rows:
        rows_by_id[f"local_{r['id']}"] = r

    if supabase:
        try:
            q = supabase.table('notification_logs').select('*,students(name)').eq('teacher_id', teacher_id)
            if status_filter and status_filter != 'all':
                q = q.eq('status', status_filter)
            if class_id is not None:
                q = q.eq('class_id', class_id)
            res = q.order('created_at', desc=True).execute()
            if res.data is not None:
                class_name_map = {c.get('class_id'): c.get('name', 'વર્ગ') for c in get_teacher_classes(teacher_id)}
                cloud_list = []
                seen_keys = set()
                for r in res.data:
                    row = dict(r)
                    stu = row.pop('students', None) or {}
                    row['student_name'] = stu.get('name') or f"વિદ્યાર્થી {row.get('student_id')}"
                    row['class_name'] = class_name_map.get(row.get('class_id'), 'વર્ગ')
                    cloud_list.append(row)
                    seen_keys.add((row.get('dedup_key'), row.get('session_id')))
                for lr in local_rows:
                    if (lr.get('dedup_key'), lr.get('session_id')) not in seen_keys:
                        cloud_list.append(lr)
                cloud_list.sort(key=lambda x: str(x.get('created_at') or ''), reverse=True)
                return cloud_list
        except Exception:
            pass

    return local_rows


def get_session_notification_summary_map(teacher_id):
    """Returns {session_id: {'sent': int, 'failed': int, 'skipped': int, 'total': int}}."""
    rows = get_notifications_for_teacher(teacher_id)
    summary = {}
    for r in rows:
        sid = r.get('session_id')
        if not sid:
            continue
        bucket = summary.setdefault(sid, {'sent': 0, 'failed': 0, 'skipped': 0, 'total': 0})
        st_val = r.get('status')
        if st_val in ('sent', 'failed', 'skipped'):
            bucket[st_val] += 1
        bucket['total'] += 1
    return summary

