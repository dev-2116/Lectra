import streamlit as st
from src.database.db import create_subject

@st.dialog("Create new subject")
def  create_subject_dialogue(teacher_id):
    # with st.form('create_subject_form'):
        st.write("Fill in the details of new subject.")
        sub_name = st.text_input('Subject name',placeholder='Intro to CS')
        sub_id = st.text_input('Subject Code',placeholder='CS101')
        sub_section = st.text_input('Section',placeholder='A')

        if sub_id and sub_name and sub_section:
            try:
                create_subject(sub_id,sub_name,sub_section,teacher_id)
                st.toast('Subject created successfully!')
                st.rerun()
            except Exception as e:
                st.error(f"Error creating subject: {e}")
        else:
            st.warning('Please fill all the fields to create a subject.')