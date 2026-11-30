from src.database.db import (
    get_teacher_classes,
    get_teacher_subjects,
    check_teacher_exists,
    teacher_login,
    create_teacher,
    get_attendance_for_teacher,
    register_student_in_class,
    get_class_enrolled_students,
    unenroll_student_from_class
)

import streamlit as st
from src.ui.base_layout import *
from src.components.header import header_dash, _get_logo_b64
from src.components.dialogue_create_class import create_class_dialogue
from src.components.class_card import class_card
from src.components.dialogue_share_class import share_class_dialogue
from src.components.add_photos import add_phhotos_dialog
from src.components.attendance_result import show_attendance_results

from src.pipelines.face_pipeline import predict_attendance, get_face_embeddings, train_classifier
from src.utils.excel_export import format_attendance_for_export, generate_excel_bytes

from src.database.config import supabase
from PIL import Image, ImageOps

import numpy as np
import pandas as pd
from datetime import datetime
import time


def teacher_screen():
    style_base_layout()
    style_background_layout()

    if st.session_state.get('is_logged_in') and 'teacher_data' in st.session_state:
        teacher_dashboard()
    else:
        teacher_auth_screen()

def teacher_dashboard():
    teacher_data = st.session_state.teacher_data
    c1, c2 = st.columns(2, vertical_alignment='center')
    with c1:
        header_dash()

    with c2:
        st.header(f"Welcome back {teacher_data['name']}! 🎉")
        if st.button(
            'Sign out',
            type='secondary',
            key='loginbackbtn',
            icon='🚪',
            width='stretch'
        ):
            st.session_state['is_logged_in'] = False
            st.session_state.pop('teacher_data', None)
            st.session_state.pop('active_class_for_students', None)
            st.rerun()

    st.space()

    if 'current_teacher_tab' not in st.session_state:
        st.session_state.current_teacher_tab = 'take_attendance'

    tab1, tab2, tab3 = st.columns(3)

    with tab1:
        t1 = 'primary' if st.session_state.current_teacher_tab == 'take_attendance' else 'tertiary'
        if st.button(
            'Take Attendance',
            type=t1,
            icon='🧑‍🏫',
            width='stretch'
        ):
            st.session_state.current_teacher_tab = 'take_attendance'
            st.rerun()

    with tab2:
        t2 = 'primary' if st.session_state.current_teacher_tab == 'manage_classes' else 'tertiary'
        if st.button(
            'Manage Classes',
            type=t2,
            icon='🏫',
            width='stretch'
        ):
            st.session_state.current_teacher_tab = 'manage_classes'
            st.rerun()

    with tab3:
        t3 = 'primary' if st.session_state.current_teacher_tab == 'attendance_records' else 'tertiary'
        if st.button(
            'Attendance Records',
            type=t3,
            icon='📋',
            width='stretch'
        ):
            st.session_state.current_teacher_tab = 'attendance_records'
            st.rerun()
    st.divider()

    if st.session_state.current_teacher_tab == 'take_attendance':
        teacher_take_attendance()
    elif st.session_state.current_teacher_tab == 'manage_classes':
        teacher_manage_classes()
    else:
        teacher_attendance_records()


# ================= TAKE ATTENDANCE =================

def teacher_take_attendance():
    teacher_id = st.session_state.teacher_data['teacher_id']
    st.header('Take AI Attendance')
    if 'attendance_images' not in st.session_state:
        st.session_state.attendance_images = []
    classes = get_teacher_classes(teacher_id)

    if not classes:
        st.warning('No classes found. Create a class first in the Manage Classes tab.')
        return
    class_options = {
        f"{c['name']} ({c['class_code']})": c['class_id']
        for c in classes}
    col1, col2 = st.columns([3, 1], vertical_alignment='bottom')
    with col1:

        selected_class_label = st.selectbox(
            'Select Class',
            options=list(class_options.keys())
        )

    with col2:

        if st.button(
            'Add Photos',
            icon='📸',
            type='primary',
            width='stretch'
        ):

            add_phhotos_dialog()

    selected_class_id = class_options[selected_class_label]

    st.divider()

    if st.session_state.attendance_images:
        st.subheader('Added Photos')
        for idx, img in enumerate(st.session_state.attendance_images):
            st.image(
                img,
                caption=f'Photo {idx+1}',
                width='stretch'
            )
        has_photos = bool(st.session_state.attendance_images)
        c1, c2 = st.columns(2)

        # ===== CLEAR =====

        with c1:

            if st.button(
                'Clear All Photos',
                icon='🗑️',
                type='tertiary',
                disabled=not has_photos,
                width='stretch'
            ):

                st.session_state.attendance_images = []

                st.toast('Cleared all photos')

                st.rerun()

        # ===== FACE ANALYSIS =====

        with c2:

            if st.button(
                'Run Face Analysis',
                icon='🤖',
                type='secondary',
                disabled=not has_photos,
                width='stretch'
            ):

                with st.spinner('Analyzing faces for selected class...'):
                    train_classifier()

                    enrolled_students = get_class_enrolled_students(selected_class_id)
                    candidate_ids = [s['student_id'] for s in enrolled_students]

                    all_detected_ids = {}

                    for idx, img in enumerate(st.session_state.attendance_images):

                        # Normalize orientation from camera EXIF
                        corrected_img = ImageOps.exif_transpose(img)
                        image_np = np.array(corrected_img.convert('RGB'))

                        detected, _, _ = predict_attendance(image_np, candidate_student_ids=candidate_ids)

                        if detected:

                            for sid in detected.keys():

                                student_id = int(sid)

                                all_detected_ids.setdefault(
                                    student_id,
                                    []
                                ).append(f'Photo {idx+1}')

                    if not enrolled_students:

                        st.warning('No students are registered in this class yet. Go to **Manage Classes** to register students with their photos.')

                    else:

                        results = []
                        attendance_to_log = []

                        current_timestamp = datetime.now().strftime(
                            "%Y-%m-%d %H:%M:%S"
                        )

                        for s in enrolled_students:

                            stu_id = int(s['student_id'])

                            sources = all_detected_ids.get(
                                stu_id,
                                []
                            )

                            is_present = len(sources) > 0

                            results.append({
                                'Roll No': s['roll_no'],
                                'Name': s['name'],
                                'ID': stu_id,
                                'Source': ", ".join(sources) if is_present else '-',
                                'Status': 'Present ✅' if is_present else 'Absent ❌'
                            })

                            attendance_to_log.append({
                                'student_id': stu_id,
                                'class_id': selected_class_id,
                                'subject_id': selected_class_id,
                                'timestamp': current_timestamp,
                                'is_present': is_present
                            })

                        st.session_state.face_attendance_results = (
                            pd.DataFrame(results),
                            attendance_to_log
                        )
                        st.rerun()

    # ===== SHOW FACE ATTENDANCE RESULTS (persisted in session_state) =====
    if st.session_state.get('face_attendance_results'):
        st.divider()
        df_results, logs = st.session_state.face_attendance_results
        show_attendance_results(df_results, logs)


# ================= MANAGE CLASSES =================

def teacher_class_students_view(c):
    class_id = c['class_id']
    class_name = c['name']
    class_code = c['class_code']

    c_back, c_title = st.columns([1.2, 3], vertical_alignment='center')
    with c_back:
        if st.button('← Back to Classes', width='stretch', type='secondary'):
            st.session_state.active_class_for_students = None
            st.rerun()
    with c_title:
        st.subheader(f"👥 {class_name} ({class_code}) — Student Roster")

    st.divider()

    # Form to register student
    with st.expander("➕ **Register New Student to This Class**", expanded=True):
        st.write("Register a student by entering their name, unique roll number for this class, and a clear photo for Face ID.")

        reg_c1, reg_c2 = st.columns(2)
        with reg_c1:
            stu_name = st.text_input("Student Name", placeholder="e.g. John Doe", key=f"stu_name_{class_id}")
        with reg_c2:
            stu_roll = st.text_input("Roll Number (Unique for this class)", placeholder="e.g. 101 or 01", key=f"stu_roll_{class_id}")

        photo_mode = st.radio("Photo Source", ["📷 Camera Snapshot", "📁 Upload Photo"], horizontal=True, key=f"photo_mode_{class_id}")
        captured_img = None

        if photo_mode == "📷 Camera Snapshot":
            cam = st.camera_input("Take student face snapshot", key=f"reg_cam_{class_id}")
            if cam:
                captured_img = ImageOps.exif_transpose(Image.open(cam))
        else:
            upload = st.file_uploader("Upload clear photo of student", type=['jpg', 'jpeg', 'png'], key=f"reg_up_{class_id}")
            if upload:
                captured_img = ImageOps.exif_transpose(Image.open(upload))

        if st.button("Register Student", type='primary', width='stretch', key=f"btn_reg_{class_id}"):
            if not stu_name.strip():
                st.warning("Please enter student name.")
            elif not stu_roll.strip():
                st.warning("Please enter roll number.")
            elif captured_img is None:
                st.warning("Please capture or upload a clear photo of the student.")
            else:
                with st.spinner("Detecting face and registering student..."):
                    img_np = np.array(captured_img.convert('RGB'))
                    embeddings = get_face_embeddings(img_np)
                    if not embeddings:
                        st.error("No face detected in photo! Please ensure the student is directly facing the camera in good lighting.")
                    else:
                        face_emb = embeddings[0].tolist()
                        res, err = register_student_in_class(class_id, stu_name.strip(), stu_roll.strip(), face_emb)
                        if err:
                            st.error(err)
                        else:
                            train_classifier()
                            st.success(f"🎉 Student '{stu_name}' (Roll No: {stu_roll}) registered successfully in {class_name}!")
                            time.sleep(1)
                            st.rerun()

    st.divider()

    # Table of registered students
    enrolled = get_class_enrolled_students(class_id)
    st.write(f"### 📋 Enrolled Students ({len(enrolled)})")

    if not enrolled:
        st.info("No students registered in this class yet. Use the form above to register your first student!")
    else:
        for s in enrolled:
            row_c1, row_c2, row_c3, row_c4 = st.columns([1.5, 3, 2, 1.5], vertical_alignment='center')
            with row_c1:
                st.markdown(f"**Roll No:** `{s['roll_no']}`")
            with row_c2:
                st.markdown(f"**{s['name']}**")
            with row_c3:
                face_badge = "✅ Face ID Ready" if s['has_face'] else "⚠️ No Face Photo"
                st.caption(face_badge)
            with row_c4:
                if st.button("🗑️ Remove", key=f"del_{class_id}_{s['student_id']}", type='tertiary', width='stretch'):
                    unenroll_student_from_class(s['student_id'], class_id)
                    train_classifier()
                    st.toast(f"Removed {s['name']} from class.")
                    time.sleep(0.5)
                    st.rerun()
            st.divider()


def teacher_manage_classes():

    teacher_id = st.session_state.teacher_data['teacher_id']

    # If active class selected, show the student registration view
    if st.session_state.get('active_class_for_students'):
        teacher_class_students_view(st.session_state.active_class_for_students)
        return

    c1, c2 = st.columns(2)

    with c1:
        st.header('Manage Classes')

    with c2:

        if st.button(
            'Create New Class',
            icon='➕',
            type='primary',
            width='stretch'
        ):

            create_class_dialogue(teacher_id)

    classes = get_teacher_classes(teacher_id)

    if not classes:

        st.info('No classes found. Click **"Create New Class"** above to set up your first class!')
        return

    for c in classes:

        stats = [
            ("🫂", 'Students', c['total_students']),
            ("📅", 'Sessions', c['total_classes']),
        ]

        def card_footer(c=c):
            col_a, col_b = st.columns(2)
            with col_a:
                if st.button(
                    f"👥 Students ({c['total_students']})",
                    key=f"stu_btn_{c['class_id']}",
                    type='primary',
                    width='stretch'
                ):
                    st.session_state.active_class_for_students = c
                    st.rerun()

            with col_b:
                if st.button(
                    f"Code: {c['class_code']}",
                    key=f"share_{c['class_code']}",
                    icon='🔗',
                    width='stretch'
                ):
                    share_class_dialogue(
                        c['name'],
                        c['class_code']
                    )

        class_card(
            name=c['name'],
            code=c['class_code'],
            stats=stats,
            footer_callback=card_footer
        )

# Legacy alias
teacher_manage_subjects = teacher_manage_classes


# ================= RECORDS =================

def teacher_attendance_records():

    st.header("Attendance Records")

    teacher_id = st.session_state.teacher_data['teacher_id']

    records = get_attendance_for_teacher(teacher_id)

    if not records:
        st.info('No attendance records found')
        return

    data = []

    for r in records:
        ts = r.get('timestamp')
        formatted_time = None
        if ts:
            try:
                formatted_time = datetime.fromisoformat(ts).strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                formatted_time = str(ts)

        student_info = r.get('students') or {}
        student_id = student_info.get('student_id') or r.get('student_id')
        student_name = student_info.get('name') or f"Student #{student_id}"

        class_info = r.get('classes') or r.get('subjects') or {}
        class_name = class_info.get('name', 'N/A')
        class_code = class_info.get('class_code') or class_info.get('subject_code', 'N/A')

        data.append({
            'ts_group': str(ts).split(".")[0] if ts else None,
            'Time': formatted_time,
            'Class': class_name,
            'Class Code': class_code,
            'student_id': student_id,
            'student_name': student_name,
            'is_present': bool(r.get('is_present', False))
        })

    df = pd.DataFrame(data)

    summary = (
        df.groupby(['ts_group', 'Time', 'Class', 'Class Code'])
        .agg(
            Present_Count=('is_present', 'sum'),
            Total_Count=('is_present', 'count')
        )
        .reset_index()
    )

    summary['Attendance Stats'] = (
        "✅ " + summary['Present_Count'].astype(str)
        + " / 📋 "
        + summary['Total_Count'].astype(str)
        + " Students"
    )

    display_df = summary.sort_values(
        by='ts_group',
        ascending=False
    )[['Time', 'Class', 'Class Code', 'Attendance Stats']]

    st.subheader('All Attendance Sessions')
    st.dataframe(
        display_df,
        hide_index=True,
        width='stretch'
    )

    st.divider()

    # ===== EXCEL EXPORT SECTION =====
    st.subheader('📥 Export Attendance to Excel (Roll Number Wise)')

    session_options = {}
    for _, row in summary.sort_values(by='ts_group', ascending=False).iterrows():
        label = f"{row['Time']} — {row['Class']} ({row['Class Code']})"
        session_options[label] = row['ts_group']

    if session_options:
        selected_session_label = st.selectbox(
            "Select Session for Detailed Sheet:",
            options=list(session_options.keys())
        )
        selected_ts = session_options[selected_session_label]

        # Filter logs for selected session
        session_data = df[df['ts_group'] == selected_ts]
        
        # Prepare roll number-wise records
        export_records = []
        for _, s_row in session_data.iterrows():
            export_records.append({
                'ID': s_row['student_id'],
                'Name': s_row['student_name'],
                'is_present': s_row['is_present'],
                'Class': s_row['Class'],
                'timestamp': s_row['Time']
            })

        formatted_session_df = format_attendance_for_export(export_records)

        # Show detailed table preview
        st.write(f"**Preview for {selected_session_label}:**")
        st.dataframe(
            formatted_session_df[['Roll No', 'Student Name', 'Mark', 'Status']],
            hide_index=True,
            width='stretch'
        )

        excel_bytes = generate_excel_bytes(formatted_session_df, sheet_name="Session_Attendance")
        clean_time_str = selected_ts.replace(":", "-").replace(" ", "_")

        c_exp1, c_exp2 = st.columns(2)
        with c_exp1:
            st.download_button(
                label=f"📥 Download Session Excel (.xlsx)",
                data=excel_bytes,
                file_name=f"Attendance_{clean_time_str}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
                width='stretch'
            )

        with c_exp2:
            # Also allow downloading master record of all sessions
            master_records = []
            for _, m_row in df.iterrows():
                master_records.append({
                    'ID': m_row['student_id'],
                    'Name': m_row['student_name'],
                    'is_present': m_row['is_present'],
                    'Class': f"{m_row['Class']} ({m_row['Class Code']})",
                    'timestamp': m_row['Time']
                })
            master_df = format_attendance_for_export(master_records)
            master_excel_bytes = generate_excel_bytes(master_df, sheet_name="All_Attendance")

            st.download_button(
                label="📁 Download All Sessions Master Excel (.xlsx)",
                data=master_excel_bytes,
                file_name=f"Master_Attendance_{datetime.now().strftime('%Y%m%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="secondary",
                width='stretch'
            )



# ================= LOGIN =================

def register_teacher(username, name, password, confirm_password):
    if not username or not name or not password or not confirm_password:
        return False, "All fields are required"

    if check_teacher_exists(username):
        return False, "Username or email already exists"

    if password != confirm_password:
        return False, "Passwords do not match"

    try:
        create_teacher(username, name, password)
        return True, "Teacher registered successfully"
    except Exception as e:
        return False, f"Unexpected error: {e}"


def login_teacher(username, password):

    if not username or not password:
        return False

    teacher = teacher_login(username, password)

    if teacher:

        st.session_state.user_role = 'teacher'
        st.session_state.teacher_data = teacher
        st.session_state.is_logged_in = True

        return True

    return False


def teacher_auth_screen():
    style_base_layout()
    style_background_layout()

    logo_b64 = _get_logo_b64()
    logo_src = f"data:image/png;base64,{logo_b64}" if logo_b64 else "logo.png"

    # Centered Header with Brand Logo (matches design in user image)
    st.markdown(
        f"""
        <div style="display: flex; flex-direction: column; align-items: center; justify-content: center; margin-top: 25px; margin-bottom: 20px;">
            <div style="background: #000000; padding: 12px 24px; border-radius: 18px; box-shadow: 0 10px 25px -5px rgba(0, 128, 255, 0.25), 0 8px 10px -6px rgba(124, 58, 237, 0.2); border: 1.5px solid rgba(124, 58, 237, 0.35); display: flex; align-items: center; justify-content: center;">
                <img src="{logo_src}" height="55px" style="object-fit: contain;">
            </div>
            <h1 style="text-align: center; margin-top: 14px; margin-bottom: 2px; font-size: 2.3rem; font-weight: 800; font-family: 'Outfit', sans-serif; letter-spacing: 0.5px;">
                <span style="color: #0F172A;">Lectra</span><span style="background: linear-gradient(135deg, #0080FF, #7C3AED); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">AI</span>
            </h1>
            <p style="text-align: center; color: #64748B; font-size: 1.0rem; font-weight: 500; margin-top: 2px; margin-bottom: 8px; font-family: 'Outfit', sans-serif;">
                Smart attendance for teachers
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    if 'teacher_auth_mode' not in st.session_state:
        st.session_state.teacher_auth_mode = 'login'

    # White Card Form
    if st.session_state.teacher_auth_mode == 'login':
        st.markdown(
            """
            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 24px; padding: 32px 30px 28px 30px; box-shadow: 0 10px 30px rgba(0, 128, 255, 0.05); max-width: 460px; margin: 0 auto 20px auto;">
                <div style="font-size: 1.6rem; font-weight: 700; color: #0F172A; margin-bottom: 4px; font-family: 'Outfit', sans-serif;">Welcome back</div>
                <div style="font-size: 0.95rem; color: #64748B; margin-bottom: 20px; font-family: 'Outfit', sans-serif;">Sign in to continue to your Lectra dashboard.</div>
            </div>
            """,
            unsafe_allow_html=True
        )

        login_user = st.text_input("Email address or username", placeholder="teacher@example.com", key="t_login_user")
        login_pass = st.text_input("Password", type="password", placeholder="Enter your password", key="t_login_pass")

        if st.button("Sign in", type="primary", width="stretch", key="t_btn_signin"):
            if not login_user.strip() or not login_pass:
                st.error("Please enter both username/email and password.")
            elif login_teacher(login_user.strip(), login_pass):
                st.success("Signed in successfully! 🎉")
                time.sleep(0.5)
                st.rerun()
            else:
                st.error("Invalid username or password.")

        st.write("")
        col_msg, col_act = st.columns([2, 1.4], vertical_alignment="center")
        with col_msg:
            st.caption("Don't have an account?")
        with col_act:
            if st.button("Create account", type="tertiary", width="stretch", key="t_btn_to_reg"):
                st.session_state.teacher_auth_mode = 'register'
                st.rerun()

    else:
        st.markdown(
            """
            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 24px; padding: 32px 30px 28px 30px; box-shadow: 0 10px 30px rgba(0, 128, 255, 0.05); max-width: 460px; margin: 0 auto 20px auto;">
                <div style="font-size: 1.6rem; font-weight: 700; color: #0F172A; margin-bottom: 4px; font-family: 'Outfit', sans-serif;">Create an account</div>
                <div style="font-size: 0.95rem; color: #64748B; margin-bottom: 20px; font-family: 'Outfit', sans-serif;">Sign up to start taking smart attendance with Lectra.</div>
            </div>
            """,
            unsafe_allow_html=True
        )

        reg_name = st.text_input("Full Name", placeholder="e.g. Prof. John Doe", key="t_reg_name")
        reg_user = st.text_input("Email address or username", placeholder="teacher@example.com", key="t_reg_user")
        reg_pass = st.text_input("Password", type="password", placeholder="Enter password", key="t_reg_pass")
        reg_conf = st.text_input("Confirm Password", type="password", placeholder="Confirm password", key="t_reg_conf")

        if st.button("Create account", type="primary", width="stretch", key="t_btn_signup"):
            success, message = register_teacher(
                reg_user.strip(),
                reg_name.strip(),
                reg_pass,
                reg_conf
            )
            if success:
                st.success(message)
                login_teacher(reg_user.strip(), reg_pass)
                time.sleep(0.8)
                st.rerun()
            else:
                st.error(message)

        st.write("")
        col_msg, col_act = st.columns([2, 1.4], vertical_alignment="center")
        with col_msg:
            st.caption("Already have an account?")
        with col_act:
            if st.button("Sign in", type="tertiary", width="stretch", key="t_btn_to_login"):
                st.session_state.teacher_auth_mode = 'login'
                st.rerun()

    st.markdown(
        """
        <div style="text-align: center; font-size: 0.85rem; color: #94A3B8; margin-top: 30px; margin-bottom: 20px; font-family: 'Outfit', sans-serif;">
            Lectra &bull; Teacher Portal
        </div>
        """,
        unsafe_allow_html=True
    )

# Aliases
teacher_screen_login = teacher_auth_screen
teacher_screen_register = teacher_auth_screen
