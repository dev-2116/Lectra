import streamlit as st
from src.components.attendance_result import show_attendance_results
from src.pipelines.voice_pipeline import process_bulk_audio
from src.database.config import supabase
from datetime import datetime
import pandas as pd

@st.dialog("Voice Attendance")
def voice_attendance_dialog(selected_class_id):
    st.write("Record classroom audio of students saying \"I'm present\". Lectra AI will identify each voice:")
    
    audio_data = st.audio_input("Record classroom audio")

    if st.button('Analyze Audio', type='primary', width='stretch'):
        if not audio_data:
            st.warning("Please record audio before analyzing.")
            return

        with st.spinner('Analyzing audio against student voice signatures...'):
            enrolled_students = []
            try:
                enrolled_res = supabase.table('class_students').select("*,students(*)").eq('class_id', selected_class_id).execute()
                enrolled_students = enrolled_res.data or []
            except Exception:
                try:
                    enrolled_res = supabase.table('subject_students').select("*,students(*)").eq('subject_id', selected_class_id).execute()
                    enrolled_students = enrolled_res.data or []
                except Exception:
                    pass

            if not enrolled_students:
                st.warning('No students are enrolled in this class yet.')
                return  

            candidate_dict = {
                s['students']['student_id']: s['students']['voice_embedding']
                for s in enrolled_students if s.get('students') and s['students'].get('voice_embedding')
            }
            if not candidate_dict:
                st.warning('No enrolled students have a voice signature registered.')
                return

            audio_bytes = audio_data.read()
            detected_scores = process_bulk_audio(audio_bytes, candidate_dict)

            results, attendance_to_log = [], []
            current_timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            for node in enrolled_students:
                student = node.get('students') or {}
                stu_id = int(student.get('student_id', 0))
                scores = detected_scores.get(stu_id, 0.0)
                is_present = bool(scores > 0)

                results.append({
                    'Name': student.get('name', 'Unknown'),
                    'ID': stu_id,
                    'Meal': '-',
                    'Source': f"{scores:.2f}" if is_present else '-',
                    'Status': 'Present ✅' if is_present else 'Absent ❌'
                })
                attendance_to_log.append({
                    'student_id': stu_id, 
                    'class_id': selected_class_id,
                    'subject_id': selected_class_id, 
                    'timestamp': current_timestamp,
                    'is_present': bool(is_present),
                    'meal': '-'
                })

            st.session_state.voice_attendance_results = (pd.DataFrame(results), attendance_to_log)
    
    if st.session_state.get('voice_attendance_results'):
        st.divider()
        df_results, logs = st.session_state.voice_attendance_results
        show_attendance_results(df_results, logs)
