import streamlit as st
from src.database.db import enroll_student_to_subject
from src.database.config import supabase
import time

@st.dialog("Enroll in SUbject")
def enroll_dialog():
    st.write("Enroll the Subject code provided by your teacher to enroll")
    join_code = st.text_input(' subject code', placeholder='eg.CS101')

    if st.button("Enroll now",type='primary',use_container_width=True):
         if join_code:
              res=supabase.table('subjects').select('subject_id,name,subject_code').eq('subject_code',join_code).execute()
              if res.data:
                 subject=res.data[0]
                 student_id=st.session_state.student_data['student_id']
                 check=supabase.table('subject_students').select('*').eq('student_id',student_id).eq('subject_id',subject['subject_id']).execute()    
                 if check.data:
                    st.warning("You are already enrolled in this subject")
                 else:
                    enroll_student_to_subject(student_id,subject['subject_id'])
                    st.success(f"Enrolled in {subject['name']} successfully!")
                    time.sleep(1)
                    st.rerun()
    else:
        st.warning("Please enter a valid subject code")