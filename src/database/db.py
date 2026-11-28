from src.database.config import supabase
import bcrypt

def hash_pass(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def check_pass(password, hashed):
    return bcrypt.checkpw(password.encode(), hashed.encode())

def check_teacher_exists(username):
    if not supabase:
        return False
    response = (supabase.table('teachers').select('username').eq('username', username).execute())
    return len(response.data) > 0

def create_teacher(username, name, password):
    if not supabase:
        return []
    data = {'username': username, 'password': hash_pass(password), 'name': name}
    response = (supabase.table('teachers').insert(data).execute())
    return response.data

def teacher_login(username, password):
    if not supabase:
        return None
    response = (supabase.table('teachers').select('*').eq('username', username).execute())
    if response.data:
        teacher = response.data[0]
        if check_pass(password, teacher['password']):
            return teacher
    return None

def get_all_students():
    if not supabase:
        return []
    try:
        response = (supabase.table('students').select('*').execute())
        return response.data or []
    except Exception as e:
        print(f"Error fetching students from Supabase: {e}")
        return []

def create_student(name, face_embedding=None, voice_embedding=None):
    if not supabase:
        return []
    try:
        data = {'name': name, 'face_embedding': face_embedding, 'voice_embedding': voice_embedding}
        response = (supabase.table('students').insert(data).execute())
        return response.data
    except Exception as e:
        print(f"Error creating student in Supabase: {e}")
        raise e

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
    if not supabase:
        return []
    try:
        # Try modern 'classes' table first
        data = {"class_code": class_code, "name": class_name, "teacher_id": teacher_id}
        response = supabase.table('classes').insert(data).execute()
        return response.data
    except Exception as e:
        # Fallback to legacy 'subjects' table if migration not yet run
        try:
            legacy_data = {"subject_code": class_code, "name": class_name, "section": "", "teacher_id": teacher_id}
            response = supabase.table('subjects').insert(legacy_data).execute()
            return response.data
        except Exception:
            raise e

def get_teacher_classes(teacher_id):
    """Fetches all classes owned by a teacher with enrolled student and session counts."""
    if not supabase:
        return []

    # 1. Try 'classes' table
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
        return classes
    except Exception:
        pass

    # 2. Fallback to legacy 'subjects' table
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
        return classes
    except Exception as e:
        print(f"Error fetching teacher classes: {e}")
        return []

def enroll_student_to_class(student_id, class_id):
    """Enrolls a student in a class and backfills past sessions as Absent."""
    if not supabase:
        return []

    res_data = []
    # Try modern table 'class_students'
    try:
        data = {'student_id': student_id, 'class_id': class_id}
        res = supabase.table('class_students').insert(data).execute()
        res_data = res.data
    except Exception:
        # Fallback to 'subject_students'
        data = {'student_id': student_id, 'subject_id': class_id}
        res = supabase.table('subject_students').insert(data).execute()
        res_data = res.data

    # Backfill all past sessions for this class as Absent (is_present: False)
    try:
        past_logs = None
        try:
            past_logs = supabase.table('attendance_logs').select('timestamp').eq('class_id', class_id).execute()
        except Exception:
            past_logs = supabase.table('attendance_logs').select('timestamp').eq('subject_id', class_id).execute()

        if past_logs and past_logs.data:
            unique_ts = sorted(list(set(
                log['timestamp'] for log in past_logs.data if log.get('timestamp')
            )))
            if unique_ts:
                try:
                    absent_logs = [
                        {'student_id': student_id, 'class_id': class_id, 'timestamp': ts, 'is_present': False}
                        for ts in unique_ts
                    ]
                    supabase.table('attendance_logs').insert(absent_logs).execute()
                except Exception:
                    absent_logs = [
                        {'student_id': student_id, 'subject_id': class_id, 'timestamp': ts, 'is_present': False}
                        for ts in unique_ts
                    ]
                    supabase.table('attendance_logs').insert(absent_logs).execute()
    except Exception as e:
        print(f"Error backfilling past attendance on enroll: {e}")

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

def unenroll_student_from_class(student_id, class_id):
    if not supabase:
        return []
    try:
        response = supabase.table('class_students').delete().eq('student_id', student_id).eq('class_id', class_id).execute()
        return response.data
    except Exception:
        response = supabase.table('subject_students').delete().eq('student_id', student_id).eq('subject_id', class_id).execute()
        return response.data

def get_student_classes(student_id):
    """Fetches all classes a student is enrolled in."""
    if not supabase:
        return []
    # 1. Try modern 'class_students' -> 'classes'
    try:
        response = supabase.table('class_students').select('*,classes(*)').eq('student_id', student_id).execute()
        if response.data:
            results = []
            for item in response.data:
                c_data = _normalize_class_row(item.get('classes') or {})
                results.append({'classes': c_data, 'subjects': c_data, 'class_id': c_data.get('class_id')})
            return results
    except Exception:
        pass

    # 2. Fallback to 'subject_students' -> 'subjects'
    try:
        response = supabase.table('subject_students').select('*,subjects(*)').eq('student_id', student_id).execute()
        results = []
        for item in (response.data or []):
            c_data = _normalize_class_row(item.get('subjects') or {})
            results.append({'classes': c_data, 'subjects': c_data, 'class_id': c_data.get('class_id')})
        return results
    except Exception as e:
        print(f"Error fetching student classes: {e}")
        return []

def get_student_attendance(student_id):
    if not supabase:
        return []
    try:
        # Try with classes first
        response = supabase.table('attendance_logs').select('*,classes(*)').eq('student_id', student_id).execute()
        if response.data:
            return [_normalize_class_row(r) for r in response.data]
    except Exception:
        pass

    try:
        response = supabase.table('attendance_logs').select('*,subjects(*)').eq('student_id', student_id).execute()
        return [_normalize_class_row(r) for r in (response.data or [])]
    except Exception as e:
        print(f"Error fetching student attendance: {e}")
        return []

def create_attendance(logs):
    """
    Inserts attendance logs, ensuring complete backward and forward compatibility
    with any combination of class_id / subject_id and with or without the meal column.
    """
    if not supabase or not logs:
        return []

    # Prepare exact column variants (mutually exclusive so extra columns never cause PGRST204)
    logs_class_meal = []
    logs_subject_meal = []
    logs_class_no_meal = []
    logs_subject_no_meal = []

    for l in logs:
        cid = l.get('class_id') or l.get('subject_id')
        sid = l.get('student_id')
        ts = l.get('timestamp')
        present = bool(l.get('is_present', False))
        meal = l.get('meal', '-')

        logs_class_meal.append({
            'student_id': sid,
            'class_id': cid,
            'timestamp': ts,
            'is_present': present,
            'meal': meal
        })
        logs_subject_meal.append({
            'student_id': sid,
            'subject_id': cid,
            'timestamp': ts,
            'is_present': present,
            'meal': meal
        })
        logs_class_no_meal.append({
            'student_id': sid,
            'class_id': cid,
            'timestamp': ts,
            'is_present': present
        })
        logs_subject_no_meal.append({
            'student_id': sid,
            'subject_id': cid,
            'timestamp': ts,
            'is_present': present
        })

    # Try variants in sequence:
    # 1. Modern schema (class_id + meal)
    # 2. Legacy schema with meal (subject_id + meal)
    # 3. Modern schema without meal (class_id)
    # 4. Legacy schema without meal (subject_id)
    variants = [
        logs_class_meal,
        logs_subject_meal,
        logs_class_no_meal,
        logs_subject_no_meal
    ]

    last_error = None
    for variant in variants:
        try:
            response = supabase.table('attendance_logs').insert(variant).execute()
            return response.data
        except Exception as e:
            last_error = e
            continue

    if last_error:
        raise last_error
    return []

def get_attendance_for_teacher(teacher_id):
    """Fetches attendance logs for all classes belonging to a teacher."""
    if not supabase:
        return []
    try:
        # 1. Try with classes table
        response = (
            supabase.table('attendance_logs')
            .select('*,classes!inner(*),students(*)')
            .eq('classes.teacher_id', teacher_id)
            .execute()
        )
        if response.data:
            results = []
            for r in response.data:
                item = dict(r)
                c_data = _normalize_class_row(r.get('classes') or {})
                item['classes'] = c_data
                item['subjects'] = c_data
                results.append(item)
            return results
    except Exception:
        pass

    try:
        # 2. Fallback to subjects table
        response = (
            supabase.table('attendance_logs')
            .select('*,subjects!inner(*),students(*)')
            .eq('subjects.teacher_id', teacher_id)
            .execute()
        )
        results = []
        for r in (response.data or []):
            item = dict(r)
            c_data = _normalize_class_row(r.get('subjects') or {})
            item['classes'] = c_data
            item['subjects'] = c_data
            results.append(item)
        return results
    except Exception as e:
        print(f"Error fetching teacher attendance: {e}")
        return []

# Legacy Aliases
create_subject = create_class
get_teacher_subjects = get_teacher_classes
enroll_student_to_subject = enroll_student_to_class
unenroll_student_from_subject = unenroll_student_from_class
get_student_subjects = get_student_classes
