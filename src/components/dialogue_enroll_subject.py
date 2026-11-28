import streamlit as st
from src.database.db import enroll_student_to_class
from src.database.config import supabase
import time

@st.dialog("Join a Class")
def enroll_dialog():
    st.write("Enter the Class Code provided by your teacher to join:")
    join_code = st.text_input('Class Code', placeholder='e.g. CS101')

    if st.button("Join Class", type='primary', width='stretch'):
        if join_code and join_code.strip():
            code = join_code.strip()
            student_id = st.session_state.student_data['student_id']

            # 1. Search in 'classes' table first
            class_item = None
            try:
                res = supabase.table('classes').select('*').eq('class_code', code).execute()
                if res.data:
                    class_item = res.data[0]
                    cid = class_item.get('class_id') or class_item.get('id')
                    c_name = class_item.get('name')
            except Exception:
                pass

            # 2. Fallback to 'subjects' table if needed
            if not class_item:
                try:
                    res = supabase.table('subjects').select('*').eq('subject_code', code).execute()
                    if res.data:
                        class_item = res.data[0]
                        cid = class_item.get('subject_id') or class_item.get('id')
                        c_name = class_item.get('name')
                except Exception:
                    pass

            if not class_item:
                st.error("Class code not found. Please verify with your teacher.")
                return

            # Check if student is already enrolled
            already_enrolled = False
            try:
                check = supabase.table('class_students').select('*').eq('student_id', student_id).eq('class_id', cid).execute()
                if check.data:
                    already_enrolled = True
            except Exception:
                try:
                    check = supabase.table('subject_students').select('*').eq('student_id', student_id).eq('subject_id', cid).execute()
                    if check.data:
                        already_enrolled = True
                except Exception:
                    pass

            if already_enrolled:
                st.warning(f"You are already enrolled in {c_name}!")
            else:
                enroll_student_to_class(student_id, cid)
                st.success(f"Enrolled in {c_name} successfully! 🎉")
                time.sleep(1)
                st.rerun()
        else:
            st.warning("Please enter a valid Class Code.")

# Legacy alias
enroll_subject_dialog = enroll_dialog
