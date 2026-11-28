
from src.database.db import (
    create_student,
    get_all_students,
    get_student_subjects,
    unenroll_student_from_subject,
    get_student_attendance,
    sync_student_past_attendance
)
from src.ui.base_layout import *
from src.components.header import header_dash
from src.pipelines.voice_pipeline import get_voice_embedding
from src.pipelines.face_pipeline import predict_attendance,get_face_embeddings,train_classifier
from src.components.dialogue_enroll_subject import enroll_dialog
import streamlit as st
from PIL import Image
import numpy as np
import time
from src.components.subject_card import subject_card

def student_dashboard():
    
    student_data = st.session_state.student_data
    student_id=student_data['student_id']
    c1, c2 = st.columns(2, vertical_alignment='center', gap='xxlarge')
    with c1:
        header_dash()
    with c2:
        st.header(f"Welcome back {student_data['name']}! ")

        if st.button('Go back',type='secondary',
    key='loginbackbtn',use_container_width=True):
            st.session_state['is_logged_in'] =False
            del st.session_state.student_data
            st.rerun() 
    st.space()
    c1,c2=st.columns(2)           
    with c1:
        st.subheader('Your enrnrolled subjects')
    with c2:
        if st.button('Enroll in Subject',type='primary',use_container_width=True):
            enroll_dialog()

    st.divider()                 
    with st.spinner('Loading your subjects...'):
        sync_student_past_attendance(student_id)
        subjects = get_student_subjects(student_id)      
        logs = get_student_attendance(student_id)

    stats_map = {}

    for log in logs:
        sid = log['subject_id']
        if sid not in stats_map:
            stats_map[sid] = {'attended': 0, 'total': 0}
        if log.get('is_present'):
            stats_map[sid]['attended'] += 1
        stats_map[sid]['total'] += 1
    cols = st.columns(2)
    def get_unenroll_callback(current_sid):
        def draw_button():
            # Add a unique key based on the subject ID!
            if st.button("Unenroll from this course", key=f"unenroll_{current_sid}", type='tertiary', use_container_width=True):
                unenroll_student_from_subject(student_id, current_sid)
                st.toast("Unenrolled successfully!")
                time.sleep(1)
                st.rerun()
        return draw_button

    # 2. Iterate through subjects
    for i, sub_node in enumerate(subjects):
        sub = sub_node['subjects']
        sid = sub['subject_id']
        stats = stats_map.get(sid, {'attended': 0, 'total': 0})
        total = stats['total']
        attended = stats['attended']
        absent = max(0, total - attended)
        pct = f"{round((attended / total) * 100)}%" if total > 0 else "0%"
        
        with cols[i % 2]:
            subject_card(
                name=sub['name'],
                code=sub['subject_code'],
                section=sub['section'],
                stats=[
                    ('📅', 'Total', total),
                    ('✅', 'Attended', attended),
                    ('❌', 'Absent', absent),
                    ('📊', 'Rate', pct)
                ],
                # Pass the dynamically generated function to the card
                footer_callback=get_unenroll_callback(sid)
            )
def student_screen():
    style_base_layout()
    style_background_layout()
    if 'student_data' in st.session_state:
        student_dashboard()
        return

    show_registration=False

    c1,c2=st.columns(2)

    with c1: header_dash()

    with c2:
        if st.button('Go back'):
            st.session_state['login_type']=None
            st.rerun()

    st.header('Login using Face ID')

    photo_source=st.camera_input('Login using your face')

    image_np=None
    if photo_source:
        image_np=np.array(Image.open(photo_source).convert("RGB"))
        with st.spinner('AI scanning...'):
            detected,_,num_faces=predict_attendance(image_np)

        if num_faces==0: st.warning('No face detected')
        elif num_faces>1: st.warning('Multiple faces detected')
        elif detected:
            student_id=list(detected.keys())[0]
            student=next((s for s in get_all_students() if s['student_id']==student_id),None)
            if student:
                st.session_state.is_logged_in=True
                st.session_state.user_role='student'
                st.session_state.student_data=student

                st.toast(f'Welcome back {student["name"]}!')

                time.sleep(1)
                st.rerun()

        else:
            st.info('Face not recognized')
            show_registration=True

    if show_registration:

        st.header('Register New Student')
        new_name=st.text_input('Enter your name')
        audio_data=st.audio_input('Record voice (optional)')
        if st.button('Create Account'):
            if not new_name or image_np is None:
                st.warning('Name and face required')
            else:
                with st.spinner('Creating account...'):
                    encodings=get_face_embeddings(image_np)
                    if not encodings:
                        st.error('Face not detected')
                    else:
                        face_emb=encodings[0].tolist()
                        voice_emb=None
                        if audio_data:
                            try: voice_emb=get_voice_embedding(audio_data.read())
                            except: pass

                        response_data=create_student(new_name,face_emb,voice_emb)

                        if response_data:

                            train_classifier()

                            st.session_state.is_logged_in=True
                            st.session_state.user_role='student'
                            st.session_state.student_data=response_data[0]

                            st.toast(f'Welcome {new_name}!')

                            time.sleep(1)
                            st.rerun()

                        else: st.error('Account creation failed')

