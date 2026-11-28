from src.database.db import (
    get_teacher_subjects,
    check_teacher_exists,
    teacher_login,
    create_teacher,
    get_attendance_for_teacher
)

import streamlit as st
from src.ui.base_layout import *
from src.components.header import header_dash
from src.components.dialogue_create_subject import create_subject_dialogue
from src.components.subject_card import subject_card
from src.components.dialogue_share_subject import share_subject_dialogue
from src.components.add_photos import add_phhotos_dialog
from src.components.attendance_result import show_attendance_results
from src.components.voice_attendance import voice_attendance_dialog

from src.pipelines.face_pipeline import predict_attendance
from src.utils.excel_export import format_attendance_for_export, generate_excel_bytes

from src.database.config import supabase

import numpy as np
import pandas as pd
from datetime import datetime
import time


def teacher_screen():
    style_base_layout()
    style_background_layout()

    if 'teacher_data' in st.session_state:
        teacher_dashboard()
    elif st.session_state.get('teacher_login_type', 'login') == 'login':
        teacher_screen_login()
    else:
        teacher_screen_register()

def teacher_dashboard():
    teacher_data = st.session_state.teacher_data
    c1, c2 = st.columns(2, vertical_alignment='center')
    with c1:
        header_dash()

    with c2:
        st.header(f"Welcome back {teacher_data['name']}! 🎉")
        if st.button(
            'Go back',
            type='secondary',
            key='loginbackbtn',
            use_container_width=True
        ):
            st.session_state['is_logged_in'] = False
            st.session_state.pop('teacher_data', None)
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
            use_container_width=True
        ):
            st.session_state.current_teacher_tab = 'take_attendance'
            st.rerun()

    with tab2:
        t2 = 'primary' if st.session_state.current_teacher_tab == 'manage_subjects' else 'tertiary'
        if st.button(
            'Manage Subjects',
            type=t2,
            icon='📚',
            use_container_width=True
        ):
            st.session_state.current_teacher_tab = 'manage_subjects'
            st.rerun()

    with tab3:
        t3 = 'primary' if st.session_state.current_teacher_tab == 'attendance_records' else 'tertiary'
        if st.button(
            'Attendance Records',
            type=t3,
            icon='📋',
            use_container_width=True
        ):
            st.session_state.current_teacher_tab = 'attendance_records'
            st.rerun()
    st.divider()

    if st.session_state.current_teacher_tab == 'take_attendance':
        teacher_take_attendance()
    elif st.session_state.current_teacher_tab == 'manage_subjects':
        teacher_manage_subjects()
    else:
        teacher_attendance_records()


# ================= TAKE ATTENDANCE =================

def teacher_take_attendance():
    teacher_id = st.session_state.teacher_data['teacher_id']
    st.header('Take AI Attendance')
    if 'attendance_images' not in st.session_state:
        st.session_state.attendance_images = []
    subjects = get_teacher_subjects(teacher_id)

    if not subjects:
        st.warning('No subjects found. Create one first.')
        return
    subject_options = {
        f"{s['name']} - {s['subject_code']}": s['subject_id']
        for s in subjects}
    col1, col2 = st.columns([3, 1], vertical_alignment='bottom')
    with col1:

        selected_subject_label = st.selectbox(
            'Select Subject',
            options=list(subject_options.keys())
        )

    with col2:

        if st.button(
            'Add Photos',
            icon='📸',
            type='primary',
            use_container_width=True
        ):

            add_phhotos_dialog()

    selected_subject_id = subject_options[selected_subject_label]

    st.divider()

    if st.session_state.attendance_images:
        st.subheader('Added Photos')
        for idx, img in enumerate(st.session_state.attendance_images):
            st.image(
                img,
                caption=f'Photo {idx+1}',
                use_container_width=True
            )
        has_photos = bool(st.session_state.attendance_images)
        c1, c2, c3 = st.columns(3)

        # ===== CLEAR =====

        with c1:

            if st.button(
                'Clear All Photos',
                icon='🗑️',
                type='tertiary',
                disabled=not has_photos,
                use_container_width=True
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
                use_container_width=True
            ):

                with st.spinner('Analyzing faces...'):

                    all_detected_ids = {}

                    for idx, img in enumerate(st.session_state.attendance_images):

                        image_np = np.array(img.convert('RGB'))

                        detected, _, _ = predict_attendance(image_np)

                        if detected:

                            for sid in detected.keys():

                                student_id = int(sid)

                                all_detected_ids.setdefault(
                                    student_id,
                                    []
                                ).append(f'Photo {idx+1}')

                    enrolled_res = (
                        supabase.table('subject_students')
                        .select("*,students(*)")
                        .eq('subject_id', selected_subject_id)
                        .execute()
                    )

                    enrolled_students = enrolled_res.data

                    if not enrolled_students:

                        st.warning('No students enrolled')

                    else:

                        results = []
                        attendance_to_log = []

                        current_timestamp = datetime.now().strftime(
                            "%Y-%m-%d %H:%M:%S"
                        )

                        for node in enrolled_students:

                            student = node['students']

                            sources = all_detected_ids.get(
                                int(student['student_id']),
                                []
                            )

                            is_present = len(sources) > 0

                            results.append({
                                'Name': student['name'],
                                'ID': student['student_id'],
                                'Source': ", ".join(sources) if is_present else '-',
                                'Status': 'Present ✅' if is_present else 'Absent ❌'
                            })

                            attendance_to_log.append({
                                'student_id': student['student_id'],
                                'subject_id': selected_subject_id,
                                'timestamp': current_timestamp,
                                'is_present': is_present
                            })

                        st.session_state.face_attendance_results = (
                            pd.DataFrame(results),
                            attendance_to_log
                        )
                        st.rerun()

        # ===== VOICE ATTENDANCE =====

        with c3:

            if st.button(
                'Use Voice Attendance',
                icon='🎤',
                type='primary',
                use_container_width=True
            ):

                voice_attendance_dialog(selected_subject_id)

    # ===== SHOW FACE ATTENDANCE RESULTS (persisted in session_state) =====
    if st.session_state.get('face_attendance_results'):
        st.divider()
        df_results, logs = st.session_state.face_attendance_results
        show_attendance_results(df_results, logs)


# ================= MANAGE SUBJECTS =================

def teacher_manage_subjects():

    teacher_id = st.session_state.teacher_data['teacher_id']

    c1, c2 = st.columns(2)

    with c1:
        st.header('Manage Subjects')

    with c2:

        if st.button(
            'Create New Subject',
            icon='➕',
            type='primary',
            use_container_width=True
        ):

            create_subject_dialogue(teacher_id)

    subjects = get_teacher_subjects(teacher_id)

    if not subjects:

        st.info('No subjects found')
        return

    for subject in subjects:

        stats = [
            ("🫂", 'Students', subject['total_students']),
            ("📅", 'Classes', subject['total_classes']),
        ]

        def share_btn(subject=subject):

            if st.button(
                f"Share Code: {subject['subject_code']}",
                key=f"share_{subject['subject_code']}",
                icon='🔗'
            ):

                share_subject_dialogue(
                    subject['name'],
                    subject['subject_code']
                )

        subject_card(
            name=subject['name'],
            code=subject['subject_code'],
            section=subject['section'],
            stats=stats,
            footer_callback=share_btn
        )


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

        data.append({
            'ts_group': str(ts).split(".")[0] if ts else None,
            'Time': formatted_time,
            'Subject': r.get('subjects', {}).get('name', 'N/A'),
            'Subject Code': r.get('subjects', {}).get('subject_code', 'N/A'),
            'student_id': student_id,
            'student_name': student_name,
            'is_present': bool(r.get('is_present', False))
        })

    df = pd.DataFrame(data)

    summary = (
        df.groupby(['ts_group', 'Time', 'Subject', 'Subject Code'])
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
    )[['Time', 'Subject', 'Subject Code', 'Attendance Stats']]

    st.subheader('All Attendance Sessions')
    st.dataframe(
        display_df,
        hide_index=True,
        use_container_width=True
    )

    st.divider()

    # ===== EXCEL EXPORT SECTION =====
    st.subheader('📥 Export Attendance to Excel (Roll Number Wise)')

    session_options = {}
    for _, row in summary.sort_values(by='ts_group', ascending=False).iterrows():
        label = f"{row['Time']} — {row['Subject']} ({row['Subject Code']})"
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
                'Subject': s_row['Subject'],
                'timestamp': s_row['Time']
            })

        formatted_session_df = format_attendance_for_export(export_records)

        # Show detailed table preview
        st.write(f"**Preview for {selected_session_label}:**")
        st.dataframe(
            formatted_session_df[['Roll No', 'Student Name', 'Mark', 'Status']],
            hide_index=True,
            use_container_width=True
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
                use_container_width=True
            )

        with c_exp2:
            # Also allow downloading master record of all sessions
            master_records = []
            for _, m_row in df.iterrows():
                master_records.append({
                    'ID': m_row['student_id'],
                    'Name': m_row['student_name'],
                    'is_present': m_row['is_present'],
                    'Subject': f"{m_row['Subject']} ({m_row['Subject Code']})",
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
                use_container_width=True
            )



# ================= LOGIN =================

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


def teacher_screen_login():

    c1, c2 = st.columns(2, vertical_alignment='center')

    with c1:
        header_dash()

    with c2:

        if st.button(
            'Go back',
            type='secondary',
            use_container_width=True
        ):

            st.session_state['login_type'] = None
            st.rerun()

    st.header('Login using password')

    teacher_username = st.text_input(
        "Enter username",
        placeholder='Enter your username'
    )

    teacher_pass = st.text_input(
        "Enter password",
        type='password',
        placeholder='Enter your password'
    )

    st.divider()

    c1, c2 = st.columns(2)

    with c1:

        if st.button(
            'Login',
            icon='🔑',
            use_container_width=True
        ):

            if not teacher_username or not teacher_pass:

                st.error("Please fill all fields")

            elif login_teacher(
                teacher_username,
                teacher_pass
            ):

                st.success("Welcome back!")

                time.sleep(1)

                st.rerun()

            else:
                st.error("Invalid username or password")

    with c2:

        if st.button(
            'Register Instead',
            icon='📝',
            type='primary',
            use_container_width=True
        ):

            st.session_state.teacher_login_type = "register"
            st.rerun()


# ================= REGISTER =================

def register_teacher(username, name, password, confirm_password):

    if not username or not name or not password or not confirm_password:
        return False, "All fields required"

    if check_teacher_exists(username):
        return False, "Username already exists"

    if password != confirm_password:
        return False, "Passwords do not match"

    try:

        create_teacher(username, name, password)

        return True, "Teacher registered successfully"

    except Exception as e:

        return False, f"Unexpected error: {e}"


def teacher_screen_register():

    c1, c2 = st.columns(2, vertical_alignment='center')

    with c1:
        header_dash()

    with c2:

        if st.button(
            'Go back',
            type='secondary',
            use_container_width=True
        ):

            st.session_state['login_type'] = None
            st.rerun()

    st.header('Register your profile')

    teacher_username = st.text_input(
        "Enter username",
        placeholder='Enter your username'
    )

    teacher_name = st.text_input(
        "Enter name",
        placeholder='Enter your name'
    )

    teacher_pass = st.text_input(
        "Enter password",
        type='password',
        placeholder='Enter your password'
    )

    teacher_confirm_pass = st.text_input(
        "Confirm password",
        type='password',
        placeholder='Confirm your password'
    )

    st.divider()

    c1, c2 = st.columns(2)

    with c1:

        if st.button(
            'Register Now',
            icon='📝',
            use_container_width=True
        ):

            success, message = register_teacher(
                teacher_username,
                teacher_name,
                teacher_pass,
                teacher_confirm_pass
            )

            if success:

                st.success(message)

                time.sleep(1)

                st.session_state.teacher_login_type = 'login'

                st.rerun()

            else:

                st.error(message)

    with c2:

        if st.button(
            'Login Instead',
            icon='🔑',
            type='primary',
            use_container_width=True
        ):

            st.session_state.teacher_login_type = 'login'

            st.rerun()