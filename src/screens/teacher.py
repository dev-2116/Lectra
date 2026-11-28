from src.database.db import (
    get_teacher_classes,
    get_teacher_subjects,
    check_teacher_exists,
    teacher_login,
    create_teacher,
    get_attendance_for_teacher
)

import streamlit as st
from src.ui.base_layout import *
from src.components.header import header_dash
from src.components.dialogue_create_class import create_class_dialogue
from src.components.class_card import class_card
from src.components.dialogue_share_class import share_class_dialogue
from src.components.add_photos import add_phhotos_dialog
from src.components.attendance_result import show_attendance_results
from src.components.voice_attendance import voice_attendance_dialog

from src.pipelines.face_pipeline import predict_attendance, predict_attendance_and_meals, train_classifier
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
            width='stretch'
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
        c1, c2, c3 = st.columns(3)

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

                with st.spinner('Analyzing faces and hand gestures...'):
                    train_classifier()

                    all_detected_ids = {}
                    all_detected_meals = {}

                    for idx, img in enumerate(st.session_state.attendance_images):

                        # Normalize orientation from camera EXIF
                        corrected_img = ImageOps.exif_transpose(img)
                        image_np = np.array(corrected_img.convert('RGB'))

                        detected, student_meals, _ = predict_attendance_and_meals(image_np)

                        if detected:

                            for sid in detected.keys():

                                student_id = int(sid)

                                all_detected_ids.setdefault(
                                    student_id,
                                    []
                                ).append(f'Photo {idx+1}')

                        if student_meals:
                            for sid, meal_val in student_meals.items():
                                student_id = int(sid)
                                if student_id not in all_detected_meals or all_detected_meals[student_id] in ('-', None):
                                    all_detected_meals[student_id] = meal_val
                                else:
                                    curr = all_detected_meals[student_id]
                                    if ('🖐🏻' in curr and '✊🏻' in meal_val) or ('✊🏻' in curr and '🖐🏻' in meal_val):
                                        all_detected_meals[student_id] = '🖐🏻✊🏻'
                                    elif meal_val != '-':
                                        all_detected_meals[student_id] = meal_val

                    enrolled_res = None
                    try:
                        enrolled_res = (
                            supabase.table('class_students')
                            .select("*,students(*)")
                            .eq('class_id', selected_class_id)
                            .execute()
                        )
                    except Exception:
                        enrolled_res = (
                            supabase.table('subject_students')
                            .select("*,students(*)")
                            .eq('subject_id', selected_class_id)
                            .execute()
                        )

                    enrolled_students = (enrolled_res.data or []) if enrolled_res else []

                    if not enrolled_students:

                        st.warning('No students are enrolled in this class yet.')

                    else:

                        results = []
                        attendance_to_log = []

                        current_timestamp = datetime.now().strftime(
                            "%Y-%m-%d %H:%M:%S"
                        )

                        for node in enrolled_students:

                            student = node.get('students') or {}
                            stu_id = int(student.get('student_id', 0))

                            sources = all_detected_ids.get(
                                stu_id,
                                []
                            )

                            is_present = len(sources) > 0
                            meal_choice = all_detected_meals.get(stu_id, '-') if is_present else '-'
                            if not meal_choice:
                                meal_choice = '-'

                            results.append({
                                'Name': student.get('name', 'Unknown'),
                                'ID': stu_id,
                                'Meal': meal_choice,
                                'Source': ", ".join(sources) if is_present else '-',
                                'Status': 'Present ✅' if is_present else 'Absent ❌'
                            })

                            attendance_to_log.append({
                                'student_id': stu_id,
                                'class_id': selected_class_id,
                                'subject_id': selected_class_id,
                                'timestamp': current_timestamp,
                                'is_present': is_present,
                                'meal': meal_choice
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
                width='stretch'
            ):

                voice_attendance_dialog(selected_class_id)

    # ===== SHOW FACE ATTENDANCE RESULTS (persisted in session_state) =====
    if st.session_state.get('face_attendance_results'):
        st.divider()
        df_results, logs = st.session_state.face_attendance_results
        show_attendance_results(df_results, logs)


# ================= MANAGE CLASSES =================

def teacher_manage_classes():

    teacher_id = st.session_state.teacher_data['teacher_id']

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

        def share_btn(c=c):

            if st.button(
                f"Share Code: {c['class_code']}",
                key=f"share_{c['class_code']}",
                icon='🔗'
            ):

                share_class_dialogue(
                    c['name'],
                    c['class_code']
                )

        class_card(
            name=c['name'],
            code=c['class_code'],
            stats=stats,
            footer_callback=share_btn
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

        meal_val = r.get('meal') or r.get('Meal') or '-'

        data.append({
            'ts_group': str(ts).split(".")[0] if ts else None,
            'Time': formatted_time,
            'Class': class_name,
            'Class Code': class_code,
            'student_id': student_id,
            'student_name': student_name,
            'Meal': meal_val,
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
                'Meal': s_row.get('Meal', '-'),
                'Class': s_row['Class'],
                'timestamp': s_row['Time']
            })

        formatted_session_df = format_attendance_for_export(export_records)

        # Show detailed table preview
        st.write(f"**Preview for {selected_session_label}:**")
        preview_cols = ['Roll No', 'Student Name', 'Mark', 'Meal', 'Status'] if 'Meal' in formatted_session_df.columns else ['Roll No', 'Student Name', 'Mark', 'Status']
        st.dataframe(
            formatted_session_df[preview_cols],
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
                    'Meal': m_row.get('Meal', '-'),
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
            width='stretch'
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
            width='stretch'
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
            width='stretch'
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
            width='stretch'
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
            width='stretch'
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
            width='stretch'
        ):

            st.session_state.teacher_login_type = 'login'

            st.rerun()
