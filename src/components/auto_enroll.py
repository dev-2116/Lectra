import streamlit as st
import time
from src.database.db import enroll_student_to_subject
from src.database.config import supabase

@st.dialog('Quick Enroll')
def auto_enroll_dialog(subject_code):
    student_id=st.session_state.student_data['student_id']
    res=supabase.table('subjects').select('subject_id,name,subject_code').eq('subject_code',subject_code).execute()
    if not res.data:
            st.error('Subject Code not found')
            if st.button('Close'):
                st.query_params.clear()
                st.rerun()
            return
    subject=res.data[0]
   
    check=supabase.table('subject_students').select('*').eq('student_id',student_id).eq('subject_id',subject['subject_id']).execute()    
    if check.data:
        st.warning("You are already enrolled in this subject")
        if st.button('Got it!'):
            st.query_params.clear()
            st.rerun()
        return
    st.markdown(f"## Enroll in {subject['name']} ?")
   
    col1,col2=st.columns(2)

    with col1:
         if st.button('No thanks'):
              st.query_params.clear()
              st.rerun()
        #  return
    with col2:
        if st.button('Yes enroll now',type='primary',use_container_width=True):
              enroll_student_to_subject(student_id,subject['subject_id'])
              st.success(f"Enrolled in {subject['name']} successfully!")
              time.sleep(1)
              st.query_params.clear()
              st.rerun()