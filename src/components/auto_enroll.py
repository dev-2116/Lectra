import streamlit as st
import time
from src.database.db import enroll_student_to_class
from src.database.config import supabase

@st.dialog('Quick Join Class')
def auto_enroll_dialog(join_code):
    if not supabase:
        st.error('Database connection unavailable')
        return

    student_id = st.session_state.student_data['student_id']
    code = str(join_code).strip()

    # Find class in 'classes' first, fallback to 'subjects'
    class_item = None
    try:
        res = supabase.table('classes').select('*').eq('class_code', code).execute()
        if res.data:
            class_item = res.data[0]
            cid = class_item.get('class_id') or class_item.get('id')
            c_name = class_item.get('name')
    except Exception:
        pass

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
        st.error('Class code not found')
        if st.button('Close', width='stretch'):
            st.query_params.clear()
            st.rerun()
        return

    # Check if already enrolled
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
        if st.button('Got it!', width='stretch'):
            st.query_params.clear()
            st.rerun()
        return

    st.markdown(f"## Join **{c_name}**?")
    st.write(f"Class Code: `{code}`")
   
    col1, col2 = st.columns(2)
    with col1:
        if st.button('No thanks', width='stretch'):
            st.query_params.clear()
            st.rerun()
    with col2:
        if st.button('Yes, join now', type='primary', width='stretch'):
            enroll_student_to_class(student_id, cid)
            st.success(f"Enrolled in {c_name} successfully! 🎉")
            time.sleep(1)
            st.query_params.clear()
            st.rerun()
