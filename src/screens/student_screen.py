from src.database.db import (
    create_student,
    get_all_students,
    get_student_classes,
    unenroll_student_from_class,
    get_student_attendance,
    sync_student_past_attendance
)
from src.ui.base_layout import *
from src.components.header import header_dash
from src.pipelines.voice_pipeline import get_voice_embedding
from src.pipelines.face_pipeline import predict_attendance, get_face_embeddings, train_classifier
from src.components.dialogue_enroll_subject import enroll_dialog
import streamlit as st
from PIL import Image
import numpy as np
import time
from src.components.subject_card import class_card

def student_dashboard():
    student_data = st.session_state.student_data
    student_id = student_data['student_id']
    c1, c2 = st.columns(2, vertical_alignment='center', gap='xxlarge')
    with c1:
        header_dash()
    with c2:
        st.header(f"Welcome back {student_data['name']}! ")

        if st.button('Go back', type='secondary', key='loginbackbtn', width='stretch'):
            st.session_state['is_logged_in'] = False
            del st.session_state.student_data
            st.rerun() 
    st.space()
    c1, c2 = st.columns(2)           
    with c1:
        st.subheader('Your Enrolled Classes')
    with c2:
        if st.button('Join a Class', type='primary', width='stretch'):
            enroll_dialog()

    st.divider()                 
    with st.spinner('Loading your classes...'):
        sync_student_past_attendance(student_id)
        classes = get_student_classes(student_id)      
        logs = get_student_attendance(student_id)

    if not classes:
        st.info("You haven't joined any classes yet. Click **'Join a Class'** above with your Class Code to join!")
        return

    stats_map = {}
    for log in logs:
        cid = log.get('class_id') or log.get('subject_id')
        if cid not in stats_map:
            stats_map[cid] = {'attended': 0, 'total': 0}
        if log.get('is_present'):
            stats_map[cid]['attended'] += 1
        stats_map[cid]['total'] += 1

    cols = st.columns(2)
    def get_unenroll_callback(current_cid):
        def draw_button():
            if st.button("Leave this class", key=f"unenroll_{current_cid}", type='tertiary', width='stretch'):
                unenroll_student_from_class(student_id, current_cid)
                st.toast("Unenrolled successfully!")
                time.sleep(1)
                st.rerun()
        return draw_button

    for i, c_node in enumerate(classes):
        c_obj = c_node.get('classes') or c_node.get('subjects') or {}
        cid = c_obj.get('class_id') or c_obj.get('subject_id')
        stats = stats_map.get(cid, {'attended': 0, 'total': 0})
        total = stats['total']
        attended = stats['attended']
        absent = max(0, total - attended)
        pct = f"{round((attended / total) * 100)}%" if total > 0 else "0%"
        
        with cols[i % 2]:
            class_card(
                name=c_obj.get('name', 'Untitled Class'),
                code=c_obj.get('class_code') or c_obj.get('subject_code', ''),
                stats=[
                    ('📅', 'Total', total),
                    ('✅', 'Attended', attended),
                    ('❌', 'Absent', absent),
                    ('📊', 'Rate', pct)
                ],
                footer_callback=get_unenroll_callback(cid)
            )

def student_screen():
    style_base_layout()
    style_background_layout()
    if 'student_data' in st.session_state:
        student_dashboard()
        return

    c1, c2 = st.columns(2, vertical_alignment='center')
    with c1: header_dash()
    with c2:
        st.header('Student Login')
        if st.button('Go back', width='stretch'):
            st.session_state['login_type'] = None
            st.rerun()
    st.divider()

    all_students = get_all_students()
    all_students = [s for s in all_students if s.get('face_embedding') is not None]

    if not all_students:
        st.warning('No students registered yet. Please register below!')
    else:
        cam_photo = st.camera_input("Verify your identity with Face ID")
        if cam_photo is not None:
            with st.spinner("Analyzing your face..."):
                img = Image.open(cam_photo).convert("RGB")
                img_array = np.array(img)
                embeddings = get_face_embeddings(img_array)
                if not embeddings:
                    st.warning("No face detected. Please position your face clearly in good lighting.")
                else:
                    classifier, label_encoder = train_classifier(all_students)
                    emb = embeddings[0]
                    prediction = classifier.predict([emb])
                    probabilities = classifier.predict_proba([emb])[0]
                    student_id = label_encoder.inverse_transform(prediction)[0]
                    confidence = max(probabilities)
                    current_student_data = next((s for s in all_students if s['student_id'] == student_id), None)
                    if current_student_data:
                        actual_emb = np.array(current_student_data['face_embedding'])
                        distance = np.linalg.norm(emb - actual_emb)
                        if distance <= 0.6:
                            st.session_state['user_role'] = 'student'
                            st.session_state['is_logged_in'] = True
                            st.session_state.student_data = current_student_data
                            st.rerun()
                        else:
                            st.warning("Face not recognized or distance too high. Try registering or retaking.")

    st.divider()
    st.markdown("### New Student? Register Here")
    new_student_name = st.text_input("Enter your full name")
    new_student_photo = st.camera_input("Take a clear profile selfie for Face ID")
    new_student_voice = st.audio_input("Record voice sample saying 'I am present' (optional)")

    if st.button('Create Account', type='primary', width='stretch'):
        if not new_student_name:
            st.warning("Please enter your name.")
            return
        if not new_student_photo:
            st.warning("Please capture a photo for Face ID login.")
            return

        with st.spinner("Setting up your AI profile..."):
            img = Image.open(new_student_photo).convert("RGB")
            embeddings = get_face_embeddings(np.array(img))
            if not embeddings:
                st.error("No face detected in photo. Please ensure face is clearly visible.")
                return

            face_emb = embeddings[0].tolist()
            voice_emb = None
            if new_student_voice is not None:
                try:
                    voice_emb = get_voice_embedding(new_student_voice.read())
                    if voice_emb is not None:
                        voice_emb = voice_emb.tolist()
                except Exception as e:
                    st.warning(f"Voice embedding generation failed: {e}")

            try:
                res = create_student(new_student_name, face_emb, voice_emb)
                st.success("Account created successfully! You can now log in using Face ID above.")
                time.sleep(1)
                st.rerun()
            except Exception as e:
                st.error(f"Error creating account: {e}")
