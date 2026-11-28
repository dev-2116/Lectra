import streamlit as st
from src.database.db import create_class

@st.dialog("Create New Class")
def create_class_dialogue(teacher_id):
    st.write("Fill in the details to create a new class:")
    class_name = st.text_input('Class Name', placeholder='e.g. Computer Science or Grade 10-A')
    class_code = st.text_input('Class Code', placeholder='e.g. CS101 or 10A')

    if st.button("Create Class", type='primary', width='stretch'):
        if class_name and class_code:
            try:
                create_class(class_code.strip(), class_name.strip(), teacher_id)
                st.toast('Class created successfully! 🎉')
                st.rerun()
            except Exception as e:
                st.error(f"Error creating class: {e}")
        else:
            st.warning('Please enter both Class Name and Class Code.')

# Legacy alias
create_subject_dialogue = create_class_dialogue
