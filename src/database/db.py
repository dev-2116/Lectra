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
            response = (supabase.table('teachers').select('username').eq('username', username).execute())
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
            response = (supabase.table('teachers').insert(data).execute())
            res = response.data or []
        except Exception as e:
            print(f"Notice: Supabase create_teacher fallback: {e}")
    local_res = ldb.local_create_teacher(username, name, password)
    return res or local_res

def teacher_login(username, password):
    if supabase:
        try:
            response = (supabase.table('teachers').select('*').eq('username', username).execute())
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
            response = (supabase.table('students').select('*').execute())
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
            response = (supabase.table('students').insert(data).execute())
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
            res = response.data or []
        except Exception:
            try:
                legacy_data = {"subject_code": class_code, "name": class_name, "section": "", "teacher_id": teacher_id}
                response = supabase.table('subjects').insert(legacy_data).execute()
                res = response.data or []
            except Exception as e:
                print(f"Notice creating class in Supabase: {e}")
    local_res = ldb.local_create_class(class_code, class_name, teacher_id)
    return res or local_res

def get_teacher_classes(teacher_id):
    """Fetches all classes owned by a teacher with enrolled student and session counts."""
    if not teacher_id:
        return []

    if supabase:
        try:
            response = (
                supabase.table('classes')
                .select('*,class_students(count),attendance_logs(timestamp)')
                .eq('teacher_id', teacher_id)
                .execute()
            )
            classes = [_normalize_class_row(c) for c in (response.data or [])]
            for c in classes:
                c['total_students'] = (
                    c.get('class_students', [{}])[0].get('count', 0)
                    if c.get('class_students')
                    else 0
                )
                attendance = c.get('attendance_logs', [])
                unique_sessions = len(
                    set(log.get('timestamp', '')[:16] for log in attendance if log.get('timestamp'))
                )
                c['total_classes'] = unique_sessions
                c.pop('class_students', None)
                c.pop('attendance_logs', None)
            if classes:
                return classes
        except Exception:
            pass

        try:
            response = (
                supabase.table('subjects')
                .select('*,subject_students(count),attendance_logs(timestamp)')
                .eq('teacher_id', teacher_id)
                .execute()
            )
            classes = [_normalize_class_row(c) for c in (response.data or [])]
            for c in classes:
                c['total_students'] = (
                    c.get('subject_students', [{}])[0].get('count', 0)
                    if c.get('subject_students')
                    else 0
                )
                attendance = c.get('attendance_logs', [])
                unique_sessions = len(
                    set(log.get('timestamp', '')[:16] for log in attendance if log.get('timestamp'))
                )
                c['total_classes'] = unique_sessions
                c.pop('subject_students', None)
                c.pop('attendance_logs', None)
            if classes:
                return classes
        except Exception as e:
            print(f"Error fetching teacher classes from Supabase: {e}")

    return ldb.local_get_teacher_classes(teacher_id)

def enroll_student_to_class(student_id, class_id):
    """Enrolls a student in a class and backfills past sessions as Absent."""
    res_data = []
    if supabase:
        try:
            data = {'student_id': student_id, 'class_id': class_id}
            res = supabase.table('class_students').insert(data).execute()
            res_data = res.data
        except Exception:
            try:
                data = {'student_id': student_id, 'subject_id': class_id}
                res = supabase.table('subject_students').insert(data).execute()
                res_data = res.data
            except Exception:
                pass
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

            student_logs = None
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
        try:
            res = (
                supabase.table('class_students')
                .select('id,roll_no,students(roll_no)')
                .eq('class_id', class_id)
                .execute()
            )
            for row in (res.data or []):
                assigned = row.get('roll_no') or (row.get('students') or {}).get('roll_no')
                if assigned and str(assigned).strip().lower() == target:
                    return True
        except Exception:
            pass

        try:
            res = (
                supabase.table('subject_students')
                .select('id,roll_no,students(roll_no)')
                .eq('subject_id', class_id)
                .execute()
            )
            for row in (res.data or []):
                assigned = row.get('roll_no') or (row.get('students') or {}).get('roll_no')
                if assigned and str(assigned).strip().lower() == target:
                    return True
        except Exception:
            pass
    return ldb.local_check_roll_no_exists_in_class(class_id, roll_no)

def register_student_in_class(class_id, name, roll_no, face_embedding):
    """
    Registers a new student with face embedding, name, and unique roll number.
    Uses Supabase if available and always ensures local SQLite storage.
    """
    clean_name = str(name).strip()
    clean_roll = str(roll_no).strip()

    if check_roll_no_exists_in_class(class_id, clean_roll):
        return None, f"રોલ નંબર '{clean_roll}' આ વર્ગમાં પહેલેથી જ ફાળવાયેલો છે."

    student_data = None
    if supabase:
        try:
            try:
                s_data = {'name': clean_name, 'roll_no': clean_roll, 'face_embedding': face_embedding}
                res = supabase.table('students').insert(s_data).execute()
                student_data = res.data[0] if res.data else None
            except Exception:
                s_data = {'name': clean_name, 'face_embedding': face_embedding}
                res = supabase.table('students').insert(s_data).execute()
                student_data = res.data[0] if res.data else None

            if student_data:
                student_id = student_data.get('student_id')
                try:
                    cs_data = {'class_id': class_id, 'student_id': student_id, 'roll_no': clean_roll}
                    supabase.table('class_students').insert(cs_data).execute()
                except Exception:
                    pass
                try:
                    sync_student_past_attendance(student_id)
                except Exception:
                    pass
                ldb.local_register_student_in_class(class_id, name, roll_no, face_embedding)
                return student_data, None
        except Exception as e:
            print(f"Notice registering student in Supabase: {e}")

    return ldb.local_register_student_in_class(class_id, name, roll_no, face_embedding)

def get_class_enrolled_students(class_id):
    """
    Fetches all enrolled students for a class, returning student_id, name, roll_no, and face status.
    """
    if supabase:
        try:
            data_rows = []
            try:
                res = supabase.table('class_students').select('*,students(*)').eq('class_id', class_id).execute()
                data_rows = res.data or []
            except Exception:
                res = supabase.table('subject_students').select('*,students(*)').eq('subject_id', class_id).execute()
                data_rows = res.data or []

            if data_rows:
                results = []
                for r in data_rows:
                    student = r.get('students') or {}
                    stu_id = student.get('student_id') or r.get('student_id')
                    name = student.get('name', 'Unknown')
                    roll_no = r.get('roll_no') or student.get('roll_no') or str(stu_id)

                    emb_payload = student.get('face_embedding')
                    if emb_payload is None:
                        emb_status = 'missing'
                    elif is_legacy_embedding(emb_payload):
                        emb_status = 'legacy'
                    elif parse_embedding_payload(emb_payload):
                        emb_status = 'ok'
                    else:
                        emb_status = 'invalid'

                    results.append({
                        'student_id': stu_id,
                        'name': name,
                        'roll_no': str(roll_no),
                        'has_face': emb_status in ('ok', 'legacy'),
                        'embedding_status': emb_status,
                        'face_embedding': emb_payload,
                        'enrollment_id': r.get('id')
                    })

                def sort_key(s):
                    r_val = s['roll_no']
                    try:
                        return (0, int(r_val))
                    except (ValueError, TypeError):
                        return (1, str(r_val))

                results.sort(key=sort_key)
                return results
        except Exception as e:
            print(f"Notice fetching enrolled students from Supabase: {e}")

    return ldb.local_get_class_enrolled_students(class_id)

def unenroll_student_from_class(student_id, class_id):
    if supabase:
        try:
            supabase.table('class_students').delete().eq('student_id', student_id).eq('class_id', class_id).execute()
        except Exception:
            try:
                supabase.table('subject_students').delete().eq('student_id', student_id).eq('subject_id', class_id).execute()
            except Exception:
                pass
    ldb.local_unenroll_student_from_class(student_id, class_id)
    return True

def create_attendance(logs):
    """
    Inserts attendance logs, ensuring complete backward and forward compatibility.
    Always persists to local SQLite as well.
    """
    if not logs:
        return []

    if supabase:
        try:
            logs_class = []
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
                    'is_present': present
                })
            supabase.table('attendance_logs').insert(logs_class).execute()
        except Exception as e:
            print(f"Notice inserting attendance to Supabase: {e}")

    ldb.local_create_attendance(logs)
    return logs

def get_attendance_for_teacher(teacher_id):
    """Fetches attendance logs for all classes belonging to a teacher."""
    if not supabase:
        return []
    try:
        response = (
            supabase.table('attendance_logs')
            .select('*,classes!inner(teacher_id,name),students(name,roll_no)')
            .eq('classes.teacher_id', teacher_id)
            .execute()
        )
        if response.data:
            return response.data
    except Exception:
        pass

    try:
        response = (
            supabase.table('attendance_logs')
            .select('*,subjects!inner(teacher_id,name),students(name,roll_no)')
            .eq('subjects.teacher_id', teacher_id)
            .execute()
        )
        if response.data:
            return response.data
    except Exception as e:
        print(f"Notice get_attendance_for_teacher from Supabase: {e}")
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
    Returns: list of student dictionaries with class and division tags.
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
                    'enrollment_id': s.get('enrollment_id')
                })

    def sort_key(st):
        try:
            return (st['class_badge'], int(st['roll_no']))
        except Exception:
            return (st['class_badge'], str(st['roll_no']))

    all_students.sort(key=sort_key)
    return all_students

def get_attendance_sessions_for_teacher(teacher_id):
    """
    Aggregates attendance logs into structured sessions grouped by class_id and timestamp.
    """
    if not teacher_id:
        return []

    if supabase:
        try:
            logs = get_attendance_for_teacher(teacher_id)
            if logs:
                sessions_map = {}
                from datetime import datetime

                for r in logs:
                    cid = r.get('class_id') or (r.get('classes') or {}).get('class_id')
                    ts = str(r.get('timestamp') or '')
                    if not ts:
                        continue

                    ts_key = ts[:16]
                    session_id = f"{cid}_{ts_key}"

                    if session_id not in sessions_map:
                        c_data = r.get('classes') or {}
                        c_name = c_data.get('name', 'General')
                        std, div = parse_class_and_division(c_name)
                        div_letter = get_division_letter(div)

                        parsed_date = "આજે"
                        parsed_time = "તાસ"
                        try:
                            clean_ts = ts.replace("Z", "+00:00")
                            dt = datetime.fromisoformat(clean_ts)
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

                    student = r.get('students') or {}
                    sessions_map[session_id]['logs'].append({
                        'student_id': r.get('student_id'),
                        'student_name': student.get('name', 'Unknown'),
                        'roll_no': student.get('roll_no', str(r.get('student_id'))),
                        'is_present': is_pres,
                        'timestamp': ts
                    })

                result = list(sessions_map.values())
                result.sort(key=lambda x: x['timestamp_raw'], reverse=True)
                return result
        except Exception as e:
            print(f"Notice fetching attendance from Supabase: {e}")

    return ldb.local_get_attendance_sessions_for_teacher(teacher_id)

def delete_attendance_session(class_id, ts_key):
    """
    Deletes all attendance logs matching a specific class and timestamp key.
    """
    if not class_id or not ts_key:
        return False
    if supabase:
        start_ts = f"{ts_key}:00"
        end_ts = f"{ts_key}:59.999999"
        try:
            supabase.table('attendance_logs').delete().eq('class_id', class_id).gte('timestamp', start_ts).lte('timestamp', end_ts).execute()
        except Exception:
            pass
    ldb.local_delete_attendance_session(class_id, ts_key)
    return True

def update_student_details(student_id, name=None, roll_no=None, class_id=None):
    """
    Updates student's name and/or roll number in students and class_students tables.
    """
    if not student_id:
        return False
    if supabase:
        try:
            if name:
                supabase.table('students').update({'name': str(name).strip()}).eq('student_id', student_id).execute()
            if roll_no and class_id:
                try:
                    supabase.table('class_students').update({'roll_no': str(roll_no).strip()}).eq('student_id', student_id).eq('class_id', class_id).execute()
                except Exception:
                    pass
        except Exception:
            pass
    ldb.local_update_student_details(student_id, name or '', roll_no or '', class_id or 0)
    return True
