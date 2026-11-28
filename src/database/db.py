from src.database.config import supabase
import bcrypt


def hash_pass(password):
    return bcrypt.hashpw(password.encode(),bcrypt.gensalt()).decode()


def check_pass(password, hashed):
    return bcrypt.checkpw(password.encode(),hashed.encode())

def check_teacher_exists(username):
    response = (supabase.table('teachers').select('username')       .eq('username', username).execute())
    return len(response.data) > 0


def create_teacher(username, name, password):
    data = { 'username': username,
        'password': hash_pass(password),
        'name': name}
    response = (supabase.table('teachers').insert(data).execute() )
    return response.data


def teacher_login(username, password):
    response = (supabase.table('teachers').select('*').eq('username', username).execute()    )
    if response.data:
        teacher = response.data[0]
        if check_pass(password, teacher['password']):
            return teacher

    return None

def get_all_students():
    try:
        response = (supabase.table('students').select('*').execute())
        return response.data or []
    except Exception as e:
        print(f"Error fetching students from Supabase: {e}")
        return []

def create_student(name, face_embedding=None, voice_embedding=None):
    try:
        data = {'name': name, 'face_embedding': face_embedding, 'voice_embedding': voice_embedding}
        response = (supabase.table('students').insert(data).execute())
        return response.data
    except Exception as e:
        print(f"Error creating student in Supabase: {e}")
        raise e

def create_subject(sub_id, sub_name, sub_section,teacher_id):
    data={"subject_code": sub_id, "name": sub_name, "section": sub_section, "teacher_id": teacher_id}
    response = (supabase.table('subjects').insert(data).execute())
    return response.data


def get_teacher_subjects(teacher_id):

    response = (supabase.table('subjects').select('*,subject_students(count),attendance_logs(timestamp)').eq('teacher_id', teacher_id).execute())
    subjects = response.data
    for sub in subjects:
        sub['total_students'] = (
            sub.get('subject_students', [{}])[0].get('count', 0)
            if sub.get('subject_students')
            else 0   )
        
        attendance = sub.get('attendance_logs', [])
        unique_sessions = len(
            set(log.get('timestamp', '')[:16] for log in attendance if log.get('timestamp'))
        )
        sub['total_classes'] = unique_sessions
        sub.pop('subject_students', None)
        sub.pop('attendance_logs', None)
    return subjects

def enroll_student_to_subject(student_id, subject_id):
    data = {'student_id': student_id, 'subject_id': subject_id}
    response = (supabase.table('subject_students').insert(data).execute())
    
    # Backfill all past classes for this subject as Absent (is_present: False)
    try:
        past_logs = (
            supabase.table('attendance_logs')
            .select('timestamp')
            .eq('subject_id', subject_id)
            .execute()
        )
        if past_logs.data:
            unique_ts = sorted(list(set(
                log['timestamp'] for log in past_logs.data if log.get('timestamp')
            )))
            if unique_ts:
                absent_logs = [
                    {
                        'student_id': student_id,
                        'subject_id': subject_id,
                        'timestamp': ts,
                        'is_present': False
                    }
                    for ts in unique_ts
                ]
                supabase.table('attendance_logs').insert(absent_logs).execute()
    except Exception as e:
        print(f"Error backfilling past attendance on enroll: {e}")

    return response.data

def sync_student_past_attendance(student_id):
    """
    Ensures that for all subjects a student is enrolled in, any past class sessions
    that took place before they joined are recorded as Absent (is_present: False).
    """
    try:
        enrolled_res = supabase.table('subject_students').select('subject_id').eq('student_id', student_id).execute()
        for item in (enrolled_res.data or []):
            sid = item['subject_id']
            # Find all unique class session timestamps for this subject
            past_logs = supabase.table('attendance_logs').select('timestamp').eq('subject_id', sid).execute()
            if not past_logs.data:
                continue

            unique_ts = set(l['timestamp'] for l in past_logs.data if l.get('timestamp'))

            # Find timestamps this student already has records for
            student_logs = (
                supabase.table('attendance_logs')
                .select('timestamp')
                .eq('subject_id', sid)
                .eq('student_id', student_id)
                .execute()
            )
            logged_ts = set(l['timestamp'] for l in (student_logs.data or []))

            missing_ts = unique_ts - logged_ts
            if missing_ts:
                absent_entries = [
                    {
                        'student_id': student_id,
                        'subject_id': sid,
                        'timestamp': ts,
                        'is_present': False
                    }
                    for ts in missing_ts
                ]
                supabase.table('attendance_logs').insert(absent_entries).execute()
    except Exception as e:
        print(f"Error syncing student past attendance: {e}")


def unenroll_student_from_subject(student_id, subject_id):
    response = (supabase.table('subject_students').delete().eq('student_id', student_id).eq('subject_id', subject_id).execute())
    return response.data

def get_student_subjects(student_id):
    response = (supabase.table('subject_students').select('*,subjects(*)').eq('student_id', student_id).execute())
    return response.data

def get_student_attendance(student_id):
    response = (supabase.table('attendance_logs').select('*,subjects(*)').eq('student_id', student_id).execute())
    return response.data    

def create_attendance(logs):
    response = (supabase.table('attendance_logs').insert(logs).execute())
    return response.data

def get_attendance_for_teacher(teacher_id):
    response = (supabase.table('attendance_logs').select('*,subjects!inner(*),students(*)').eq('subjects.teacher_id', teacher_id).execute())
    return response.data


