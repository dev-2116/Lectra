import streamlit as st
import numpy as np
import pandas as pd
from PIL import Image, ImageOps
import io
import time
import uuid
from datetime import datetime

from src.database.db import (
    check_teacher_exists,
    create_teacher,
    teacher_login,
    get_teacher_classes,
    create_class,
    register_student_in_class,
    get_class_enrolled_students,
    unenroll_student_from_class,
    create_attendance,
    parse_class_and_division,
    get_division_letter,
    get_all_students_for_teacher,
    get_attendance_sessions_for_teacher,
    delete_attendance_session,
    update_student_details
)
from src.ui.base_layout import style_dashboard_layout, style_base_layout, style_background_layout
from src.components.header import _get_logo_b64
from src.pipelines.face_pipeline import predict_attendance, get_face_embeddings, train_classifier
from src.utils.excel_export import format_attendance_for_export, generate_excel_bytes


# ================= INITIALIZATION & NAVIGATION =================

def teacher_screen():
    if not (st.session_state.get('is_logged_in') and 'teacher_data' in st.session_state):
        teacher_auth_screen()
        return

    style_dashboard_layout()
    _init_session_state()
    _render_sidebar()

    active_tab = st.session_state.get('active_nav', 'dashboard')
    if active_tab == 'dashboard':
        view_dashboard()
    elif active_tab == 'students':
        view_students()
    elif active_tab == 'attendance':
        view_attendance()
    elif active_tab == 'history':
        view_attendance_history()


def _init_session_state():
    if 'active_nav' not in st.session_state:
        st.session_state.active_nav = 'dashboard'
    if 'selected_standard' not in st.session_state:
        st.session_state.selected_standard = 'Class 10'
    if 'selected_division' not in st.session_state:
        st.session_state.selected_division = 'Division A'
    if 'attendance_images' not in st.session_state:
        st.session_state.attendance_images = []
    if 'attendance_results' not in st.session_state:
        st.session_state.attendance_results = None
    if 'show_add_student_dialog' not in st.session_state:
        st.session_state.show_add_student_dialog = False
    if 'student_search_query' not in st.session_state:
        st.session_state.student_search_query = ''


def _get_teacher_standards_and_divisions(teacher_id):
    classes = get_teacher_classes(teacher_id)
    standards_set = set()
    divisions_set = set()

    for c in classes:
        std, div = parse_class_and_division(c.get('name', ''))
        standards_set.add(std)
        divisions_set.add(div)

    # Defaults if teacher is new
    if not standards_set:
        standards_set = {'Class 10', 'Class 9', 'Class 8', 'Class 7'}
    if not divisions_set:
        divisions_set = {'Division A', 'Division B'}

    def std_sort(s):
        try:
            return int(''.join(filter(str.isdigit, s)))
        except Exception:
            return 999

    sorted_standards = sorted(list(standards_set), key=std_sort, reverse=True)
    sorted_divisions = sorted(list(divisions_set))
    return sorted_standards, sorted_divisions, classes


def _resolve_or_create_class_id(teacher_id, standard, division):
    classes = get_teacher_classes(teacher_id)
    std_clean = str(standard).strip().lower()
    div_clean = str(division).strip().lower()

    for c in classes:
        c_std, c_div = parse_class_and_division(c.get('name', ''))
        if c_std.strip().lower() == std_clean and c_div.strip().lower() == div_clean:
            return c.get('class_id') or c.get('subject_id')

    # If class does not exist for this teacher, auto-create it
    clean_std_name = str(standard).strip()
    clean_div_name = str(division).strip()
    div_let = get_division_letter(clean_div_name)
    std_num = ''.join(filter(str.isdigit, clean_std_name)) or '10'
    auto_code = f"C{std_num}{div_let}{uuid.uuid4().hex[:3]}".upper()
    auto_name = f"{clean_std_name} — {clean_div_name}"

    try:
        res = create_class(auto_code, auto_name, teacher_id)
        if res:
            return res[0].get('class_id') or res[0].get('subject_id')
    except Exception as e:
        print(f"Notice auto-creating class: {e}")

    return classes[0].get('class_id') if classes else None


# ================= SIDEBAR NAVIGATION =================

def _render_sidebar():
    with st.sidebar:
        # AttendAI Brand Header
        st.markdown(
            """
            <div style="display: flex; align-items: center; gap: 12px; padding: 6px 4px 22px 4px;">
                <div style="width: 44px; height: 44px; border-radius: 12px; background: #2563EB; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 14px rgba(37, 99, 235, 0.28);">
                    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M3 7V5a2 2 0 0 1 2-2h2"></path>
                        <path d="M17 3h2a2 2 0 0 1 2 2v2"></path>
                        <path d="M21 17v2a2 2 0 0 1-2 2h-2"></path>
                        <path d="M7 21H5a2 2 0 0 1-2-2v-2"></path>
                        <circle cx="9" cy="10" r="1" fill="white"></circle>
                        <circle cx="15" cy="10" r="1" fill="white"></circle>
                        <path d="M8.5 14c1.2 1.3 5.8 1.3 7 0"></path>
                    </svg>
                </div>
                <div>
                    <div style="font-size: 1.25rem; font-weight: 800; color: #0F172A; font-family: 'Plus Jakarta Sans', sans-serif; letter-spacing: -0.3px;">AttendAI</div>
                    <div style="font-size: 0.78rem; color: #64748B; font-weight: 500;">Teacher Portal</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

        curr = st.session_state.active_nav

        # Navigation Menu Buttons
        if st.button("⊞  Dashboard", key="nav_dash", type="primary" if curr == "dashboard" else "secondary", width="stretch"):
            st.session_state.active_nav = "dashboard"
            st.rerun()

        if st.button("👥  Students", key="nav_stu", type="primary" if curr == "students" else "secondary", width="stretch"):
            st.session_state.active_nav = "students"
            st.rerun()

        if st.button("📋  Attendance", key="nav_att", type="primary" if curr == "attendance" else "secondary", width="stretch"):
            st.session_state.active_nav = "attendance"
            st.rerun()

        if st.button("🕒  Attendance History", key="nav_hist", type="primary" if curr == "history" else "secondary", width="stretch"):
            st.session_state.active_nav = "history"
            st.rerun()

        st.write("")
        st.write("")
        st.write("")

        # Bottom Actions
        if st.button("⚙️  School Settings", key="nav_settings", type="secondary", width="stretch"):
            school_settings_dialog()

        if st.button("🚪  Logout", key="nav_logout", type="secondary", width="stretch"):
            st.session_state.is_logged_in = False
            st.session_state.pop('teacher_data', None)
            st.session_state.pop('active_nav', None)
            st.rerun()


# ================= SCREEN 1: DASHBOARD =================

def view_dashboard():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    # Greeting based on local time
    hour = datetime.now().hour
    if hour < 12:
        greeting_time = "Good Morning"
    elif hour < 17:
        greeting_time = "Good Afternoon"
    else:
        greeting_time = "Good Evening"

    standards, divisions, _ = _get_teacher_standards_and_divisions(teacher_id)

    # Top Header & Controls Row
    col_head, col_ctrl = st.columns([1.6, 2.4], vertical_alignment="center")

    with col_head:
        st.markdown(
            f"""
            <div style="margin-bottom: 4px;">
                <span style="font-size: 0.82rem; font-weight: 600; color: #64748B; letter-spacing: 0.3px;">Teacher Portal</span>
                <h1 style="font-size: 2.1rem; font-weight: 800; color: #0F172A; margin: 2px 0; text-align: left;">{greeting_time}, Teacher 👋</h1>
                <p style="font-size: 0.92rem; color: #64748B; margin: 0;">Here's what's happening with your classroom today.</p>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col_ctrl:
        c_std, c_div, c_ref, c_date = st.columns([1.2, 1.2, 0.9, 1.2], vertical_alignment="center")

        with c_std:
            std_idx = standards.index(st.session_state.selected_standard) if st.session_state.selected_standard in standards else 0
            selected_std = st.selectbox("Standard / Class", options=standards, index=std_idx, label_visibility="collapsed", key="dash_std")
            st.session_state.selected_standard = selected_std

        with c_div:
            div_idx = divisions.index(st.session_state.selected_division) if st.session_state.selected_division in divisions else 0
            selected_div = st.selectbox("Division", options=divisions, index=div_idx, label_visibility="collapsed", key="dash_div")
            st.session_state.selected_division = selected_div

        with c_ref:
            if st.button("🔄 Refresh", key="dash_btn_ref", width="stretch"):
                st.rerun()

        with c_date:
            today_label = datetime.now().strftime("%d %b %Y")
            st.markdown(
                f"""
                <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; padding: 8px 12px; text-align: center; font-size: 0.85rem; font-weight: 600; color: #475569; box-shadow: 0 1px 2px rgba(0,0,0,0.03);">
                    📅 {today_label}
                </div>
                """,
                unsafe_allow_html=True
            )

    st.write("")

    # Resolve active class ID & enrolled students
    class_id = _resolve_or_create_class_id(teacher_id, st.session_state.selected_standard, st.session_state.selected_division)
    enrolled_students = get_class_enrolled_students(class_id) if class_id else []
    total_class_students = len(enrolled_students)

    # Compute Today's Attendance stats for this classroom
    today_prefix = datetime.now().strftime("%Y-%m-%d")
    all_sessions = get_attendance_sessions_for_teacher(teacher_id)
    today_sessions = [s for s in all_sessions if s['class_id'] == class_id and s['timestamp_raw'].startswith(today_prefix)]

    if today_sessions:
        latest_today = today_sessions[0]
        present_today = latest_today['present_count']
        absent_today = latest_today['total_count'] - present_today
        rate_today = round((present_today / latest_today['total_count'] * 100)) if latest_today['total_count'] > 0 else 0
    else:
        present_today = 0
        absent_today = 0
        rate_today = 0

    # SELECTED CLASSROOM BANNER
    st.markdown(
        f"""
        <div style="background: #EFF6FF; border: 1px solid #DBEAFE; border-radius: 14px; padding: 18px 24px; display: flex; justify-content: space-between; align-items: center; margin-bottom: 22px;">
            <div>
                <div style="font-size: 0.75rem; font-weight: 700; color: #3B82F6; letter-spacing: 0.6px; text-transform: uppercase; margin-bottom: 4px;">SELECTED CLASSROOM</div>
                <div style="font-size: 1.35rem; font-weight: 800; color: #1E3A8A; font-family: 'Plus Jakarta Sans', sans-serif;">
                    {st.session_state.selected_standard} — {st.session_state.selected_division}
                </div>
            </div>
            <div style="text-align: right;">
                <div style="font-size: 0.78rem; font-weight: 600; color: #3B82F6;">Students</div>
                <div style="font-size: 1.75rem; font-weight: 800; color: #1E3A8A; line-height: 1;">{total_class_students}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    # 4 OVERVIEW METRIC CARDS
    c_m1, c_m2, c_m3, c_m4 = st.columns(4)

    with c_m1:
        st.markdown(
            f"""
            <div class="attend-card" style="padding: 20px 22px; height: 100%;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                    <div style="width: 40px; height: 40px; border-radius: 10px; background: #EFF6FF; color: #2563EB; display: flex; align-items: center; justify-content: center; font-size: 1.25rem;">
                        👥
                    </div>
                    <span style="font-size: 0.75rem; color: #94A3B8; font-weight: 500;">Overview</span>
                </div>
                <div style="font-size: 2.1rem; font-weight: 800; color: #0F172A; line-height: 1.1; margin-bottom: 4px;">{total_class_students}</div>
                <div style="font-size: 0.95rem; font-weight: 600; color: #1E293B; margin-bottom: 2px;">Total Students</div>
                <div style="font-size: 0.8rem; color: #64748B;">Registered students</div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with c_m2:
        st.markdown(
            f"""
            <div class="attend-card" style="padding: 20px 22px; height: 100%;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                    <div style="width: 40px; height: 40px; border-radius: 10px; background: #ECFDF5; color: #059669; display: flex; align-items: center; justify-content: center; font-size: 1.25rem;">
                        🏃
                    </div>
                    <span style="font-size: 0.75rem; color: #94A3B8; font-weight: 500;">Overview</span>
                </div>
                <div style="font-size: 2.1rem; font-weight: 800; color: #0F172A; line-height: 1.1; margin-bottom: 4px;">{present_today}</div>
                <div style="font-size: 0.95rem; font-weight: 600; color: #1E293B; margin-bottom: 2px;">Present Today</div>
                <div style="font-size: 0.8rem; color: #64748B;">Students present</div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with c_m3:
        st.markdown(
            f"""
            <div class="attend-card" style="padding: 20px 22px; height: 100%;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                    <div style="width: 40px; height: 40px; border-radius: 10px; background: #FEF2F2; color: #DC2626; display: flex; align-items: center; justify-content: center; font-size: 1.25rem;">
                        👤
                    </div>
                    <span style="font-size: 0.75rem; color: #94A3B8; font-weight: 500;">Overview</span>
                </div>
                <div style="font-size: 2.1rem; font-weight: 800; color: #0F172A; line-height: 1.1; margin-bottom: 4px;">{absent_today}</div>
                <div style="font-size: 0.95rem; font-weight: 600; color: #1E293B; margin-bottom: 2px;">Absent Today</div>
                <div style="font-size: 0.8rem; color: #64748B;">Students absent</div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with c_m4:
        st.markdown(
            f"""
            <div class="attend-card" style="padding: 20px 22px; height: 100%;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                    <div style="width: 40px; height: 40px; border-radius: 10px; background: #F5F3FF; color: #7C3AED; display: flex; align-items: center; justify-content: center; font-size: 1.25rem;">
                        🎯
                    </div>
                    <span style="font-size: 0.75rem; color: #94A3B8; font-weight: 500;">Overview</span>
                </div>
                <div style="font-size: 2.1rem; font-weight: 800; color: #0F172A; line-height: 1.1; margin-bottom: 4px;">{rate_today}%</div>
                <div style="font-size: 0.95rem; font-weight: 600; color: #1E293B; margin-bottom: 2px;">Attendance Rate</div>
                <div style="font-size: 0.8rem; color: #64748B;">Today's attendance</div>
            </div>
            """,
            unsafe_allow_html=True
        )

    st.write("")

    # LOWER SECTION: AI Attendance & Quick Actions
    col_ai, col_qa = st.columns([1.25, 1.0])

    with col_ai:
        st.markdown(
            """
            <div class="attend-card" style="padding: 28px 24px; min-height: 240px; display: flex; flex-direction: column; justify-content: space-between;">
                <div>
                    <div style="width: 44px; height: 44px; border-radius: 12px; background: #EFF6FF; color: #2563EB; display: flex; align-items: center; justify-content: center; font-size: 1.35rem; margin-bottom: 16px;">
                        📸
                    </div>
                    <div style="font-size: 1.25rem; font-weight: 700; color: #0F172A; margin-bottom: 8px;">AI Attendance</div>
                    <div style="font-size: 0.92rem; color: #64748B; line-height: 1.5; margin-bottom: 20px;">
                        Upload a classroom photograph and let AI recognize registered students automatically.
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )
        if st.button("Take Attendance  →", type="primary", key="dash_btn_take_att", width="stretch"):
            st.session_state.active_nav = "attendance"
            st.rerun()

    with col_qa:
        st.markdown(
            """
            <div class="attend-card" style="padding: 24px 24px 18px 24px; min-height: 240px; display: flex; flex-direction: column; justify-content: space-between;">
                <div>
                    <div style="font-size: 1.25rem; font-weight: 700; color: #0F172A; margin-bottom: 4px;">Quick Actions</div>
                    <div style="font-size: 0.88rem; color: #64748B; margin-bottom: 18px;">Manage your classroom easily.</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )
        c_qa1, c_qa2 = st.columns(1)
        with c_qa1:
            if st.button("➕  Add New Student  →", type="secondary", key="dash_btn_quick_add", width="stretch", help="Register student details and face photos"):
                st.session_state.active_nav = "students"
                st.session_state.show_add_student_dialog = True
                st.rerun()

        with c_qa2:
            if st.button("👁️  View Attendance  →", type="secondary", key="dash_btn_quick_view", width="stretch", help="Check previous attendance records"):
                st.session_state.active_nav = "history"
                st.rerun()


# ================= SCREEN 2: STUDENTS =================

def _render_avatar(name):
    clean = str(name).strip()
    initials = "".join([part[0].upper() for part in clean.split()[:2]]) or "ST"
    palette = [
        ("#EFF6FF", "#2563EB"),
        ("#ECFDF5", "#059669"),
        ("#F5F3FF", "#7C3AED"),
        ("#FFFBEB", "#D97706"),
        ("#FDF2F8", "#DB2777")
    ]
    bg, fg = palette[abs(hash(clean)) % len(palette)]
    return f"""
    <div style="width: 38px; height: 38px; border-radius: 50%; background: {bg}; color: {fg}; font-weight: 700; font-size: 0.88rem; display: flex; align-items: center; justify-content: center; border: 1.5px solid {fg}30; flex-shrink: 0;">
        {initials}
    </div>
    """

def view_students():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    if st.session_state.get('show_add_student_dialog'):
        st.session_state.show_add_student_dialog = False
        add_student_dialog()

    # Top Header
    col_t1, col_t2 = st.columns([2.5, 1.2], vertical_alignment="center")
    with col_t1:
        st.markdown(
            """
            <div>
                <h1 style="font-size: 2.1rem; font-weight: 800; color: #0F172A; margin: 0; text-align: left;">Students</h1>
                <p style="font-size: 0.92rem; color: #64748B; margin-top: 4px;">Register and manage students for AttendAI.</p>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col_t2:
        if st.button("➕ Add Student", type="primary", key="stu_btn_add_top", width="stretch"):
            add_student_dialog()

    st.write("")

    # Fetch all students for this teacher
    all_students = get_all_students_for_teacher(teacher_id)
    total_students = len(all_students)
    registered_faces = sum(1 for s in all_students if s['has_face'])
    unique_classes = len(set(s['class_badge'] for s in all_students))

    # 3 KPI Cards
    k1, k2, k3 = st.columns(3)
    with k1:
        st.markdown(
            f"""
            <div class="attend-card" style="padding: 20px 22px;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                    <span style="font-size: 0.9rem; font-weight: 600; color: #475569;">Total Students</span>
                    <div style="width: 36px; height: 36px; border-radius: 10px; background: #EFF6FF; color: #2563EB; display: flex; align-items: center; justify-content: center; font-size: 1.1rem;">
                        👥
                    </div>
                </div>
                <div style="font-size: 2.1rem; font-weight: 800; color: #0F172A; line-height: 1.1; margin-bottom: 4px;">{total_students}</div>
                <div style="font-size: 0.8rem; color: #64748B;">Registered in AttendAI</div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with k2:
        st.markdown(
            f"""
            <div class="attend-card" style="padding: 20px 22px;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                    <span style="font-size: 0.9rem; font-weight: 600; color: #475569;">Registered Faces</span>
                    <div style="width: 36px; height: 36px; border-radius: 10px; background: #ECFDF5; color: #059669; display: flex; align-items: center; justify-content: center; font-size: 1.1rem;">
                        👤
                    </div>
                </div>
                <div style="font-size: 2.1rem; font-weight: 800; color: #0F172A; line-height: 1.1; margin-bottom: 4px;">{registered_faces}</div>
                <div style="font-size: 0.8rem; color: #64748B;">Photographs uploaded</div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with k3:
        st.markdown(
            f"""
            <div class="attend-card" style="padding: 20px 22px;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                    <span style="font-size: 0.9rem; font-weight: 600; color: #475569;">Classes Represented</span>
                    <div style="width: 36px; height: 36px; border-radius: 10px; background: #F5F3FF; color: #7C3AED; display: flex; align-items: center; justify-content: center; font-size: 1.1rem;">
                        🎓
                    </div>
                </div>
                <div style="font-size: 2.1rem; font-weight: 800; color: #0F172A; line-height: 1.1; margin-bottom: 4px;">{unique_classes}</div>
                <div style="font-size: 0.8rem; color: #64748B;">Unique class divisions</div>
            </div>
            """,
            unsafe_allow_html=True
        )

    st.write("")

    # Search Bar
    search_query = st.text_input(
        "Search students",
        placeholder="🔍 Search by name, roll number or class...",
        label_visibility="collapsed",
        key="stu_search_input"
    ).strip().lower()

    filtered_students = all_students
    if search_query:
        filtered_students = [
            s for s in all_students
            if search_query in s['name'].lower() or search_query in str(s['roll_no']).lower() or search_query in s['class_badge'].lower()
        ]

    st.write("")

    # Student Table Container
    st.markdown(
        """
        <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 16px; padding: 12px 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.03);">
            <div style="display: flex; align-items: center; padding: 12px 0 14px 0; border-bottom: 1px solid #F1F5F9; font-size: 0.82rem; font-weight: 700; color: #64748B; text-transform: uppercase; letter-spacing: 0.5px;">
                <div style="flex: 2.4;">Student</div>
                <div style="flex: 1.1;">Roll Number</div>
                <div style="flex: 1.1;">Class</div>
                <div style="flex: 1.3;">Face Status</div>
                <div style="flex: 0.9; text-align: right;">Actions</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    if not filtered_students:
        st.markdown(
            """
            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 40px 20px; text-align: center; margin-top: 10px;">
                <div style="font-size: 2rem; margin-bottom: 8px;">👥</div>
                <div style="font-size: 1.1rem; font-weight: 700; color: #1E293B;">No students found</div>
                <div style="font-size: 0.88rem; color: #64748B; margin-top: 4px;">Click <b>+ Add Student</b> above to register your first student with Face ID.</div>
            </div>
            """,
            unsafe_allow_html=True
        )
        return

    # Render Rows
    for s in filtered_students:
        avatar_html = _render_avatar(s['name'])
        status_pill = (
            '<span style="background: #ECFDF5; color: #059669; border-radius: 9999px; padding: 4px 12px; font-weight: 600; font-size: 0.8rem;">Registered</span>'
            if s['has_face']
            else '<span style="background: #FEF3C7; color: #D97706; border-radius: 9999px; padding: 4px 12px; font-weight: 600; font-size: 0.8rem;">Pending</span>'
        )

        with st.container():
            col_s, col_r, col_c, col_st, col_act = st.columns([2.4, 1.1, 1.1, 1.3, 0.9], vertical_alignment="center")

            with col_s:
                st.markdown(
                    f"""
                    <div style="display: flex; align-items: center; gap: 12px; padding: 6px 0;">
                        {avatar_html}
                        <div>
                            <div style="font-weight: 700; color: #0F172A; font-size: 0.95rem;">{s['name']}</div>
                            <div style="font-size: 0.8rem; color: #64748B;">{s['division']}</div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

            with col_r:
                st.markdown(f"<span style='font-weight: 600; color: #334155; font-size: 0.92rem;'>{s['roll_no']}</span>", unsafe_allow_html=True)

            with col_c:
                st.markdown(f"<span style='font-weight: 600; color: #334155; font-size: 0.92rem;'>{s['class_badge']}</span>", unsafe_allow_html=True)

            with col_st:
                st.markdown(status_pill, unsafe_allow_html=True)

            with col_act:
                ca1, ca2 = st.columns(2)
                with ca1:
                    if st.button("✏️", key=f"btn_edit_{s['student_id']}_{s['class_id']}", help="Edit student"):
                        edit_student_dialog(s)
                with ca2:
                    if st.button("🗑️", key=f"btn_del_{s['student_id']}_{s['class_id']}", help="Delete student"):
                        unenroll_student_from_class(s['student_id'], s['class_id'])
                        train_classifier()
                        st.toast(f"Removed {s['name']}", icon="🗑️")
                        st.rerun()

            st.markdown("<hr style='margin: 0; border: none; border-top: 1px solid #F1F5F9;' />", unsafe_allow_html=True)


# ================= SCREEN 3: ATTENDANCE =================

def view_attendance():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    st.markdown(
        """
        <div>
            <h1 style="font-size: 2.1rem; font-weight: 800; color: #0F172A; margin: 0; text-align: left;">Attendance</h1>
            <p style="font-size: 0.92rem; color: #64748B; margin-top: 4px;">Select the class and division, then upload a classroom photo.</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.write("")

    standards, divisions, _ = _get_teacher_standards_and_divisions(teacher_id)

    # CARD 1: Class Details
    st.markdown(
        """
        <div class="attend-card" style="padding: 22px 24px; margin-bottom: 20px;">
            <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 16px;">
                <div style="width: 38px; height: 38px; border-radius: 10px; background: #F5F3FF; color: #7C3AED; display: flex; align-items: center; justify-content: center; font-size: 1.2rem;">
                    🎓
                </div>
                <div>
                    <div style="font-size: 1.1rem; font-weight: 700; color: #0F172A;">Class Details</div>
                    <div style="font-size: 0.85rem; color: #64748B;">Choose the classroom for this attendance session.</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    c_cd1, c_cd2 = st.columns(2)
    with c_cd1:
        std_idx = standards.index(st.session_state.selected_standard) if st.session_state.selected_standard in standards else 0
        chosen_std = st.selectbox("Standard / Class", options=standards, index=std_idx, key="att_std_sel")
        st.session_state.selected_standard = chosen_std

    with c_cd2:
        div_idx = divisions.index(st.session_state.selected_division) if st.session_state.selected_division in divisions else 0
        chosen_div = st.selectbox("Division", options=divisions, index=div_idx, key="att_div_sel")
        st.session_state.selected_division = chosen_div

    class_id = _resolve_or_create_class_id(teacher_id, chosen_std, chosen_div)
    enrolled_students = get_class_enrolled_students(class_id) if class_id else []

    # CARD 2: Classroom Photo
    st.markdown(
        """
        <div class="attend-card" style="padding: 22px 24px; margin-top: 10px; margin-bottom: 16px;">
            <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 16px;">
                <div style="width: 38px; height: 38px; border-radius: 10px; background: #EFF6FF; color: #2563EB; display: flex; align-items: center; justify-content: center; font-size: 1.2rem;">
                    📷
                </div>
                <div>
                    <div style="font-size: 1.1rem; font-weight: 700; color: #0F172A;">Classroom Photo</div>
                    <div style="font-size: 0.85rem; color: #64748B;">Upload a photo containing multiple students.</div>
                </div>
            </div>
            <div style="border: 2px dashed #CBD5E1; border-radius: 14px; padding: 32px 20px 20px 20px; text-align: center; background: #F8FAFC; margin-bottom: 16px;">
                <div style="width: 48px; height: 48px; border-radius: 50%; background: #EFF6FF; color: #2563EB; display: inline-flex; align-items: center; justify-content: center; font-size: 1.4rem; margin-bottom: 10px; box-shadow: 0 2px 6px rgba(37, 99, 235, 0.12);">
                    ↑
                </div>
                <div style="font-size: 1.1rem; font-weight: 700; color: #0F172A; margin-bottom: 4px;">Click to upload classroom photo</div>
                <div style="font-size: 0.85rem; color: #64748B; font-weight: 500;">JPG, JPEG or PNG</div>
                <div style="font-size: 0.78rem; color: #94A3B8;">Maximum 20 MB</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    photo_mode = st.radio("Input Source", options=["Upload Image File", "Use Camera"], horizontal=True, label_visibility="collapsed")
    uploaded_image = None

    if photo_mode == "Upload Image File":
        uploaded_image = st.file_uploader(
            "Upload classroom photo",
            type=['jpg', 'jpeg', 'png'],
            label_visibility="collapsed",
            key="att_file_upload"
        )
    else:
        uploaded_image = st.camera_input("Capture classroom photo", key="att_cam_upload")

    st.write("")

    if st.button("📷 Analyze Attendance", type="primary", key="btn_run_analysis", width="stretch"):
        if not uploaded_image:
            st.error("Please upload or capture a classroom photo first.")
            return

        if not enrolled_students:
            st.warning(f"No students enrolled in {chosen_std} — {chosen_div}. Please add students first.")
            return

        with st.spinner("Analyzing classroom photo with AI Face Recognition..."):
            train_classifier()
            candidate_ids = [s['student_id'] for s in enrolled_students]

            img_pil = Image.open(uploaded_image)
            corrected_img = ImageOps.exif_transpose(img_pil)
            image_np = np.array(corrected_img.convert('RGB'))

            detected_ids, _, num_detected = predict_attendance(image_np, candidate_student_ids=candidate_ids)

            if num_detected == 0:
                st.warning("⚠️ No faces were detected in the classroom photograph. Please make sure the photo is well-lit and students are facing the camera.")

            attendance_results = []
            attendance_logs = []
            curr_ts = datetime.now().isoformat()

            detected_keys = [str(k) for k in (detected_ids or {}).keys()]

            for s in enrolled_students:
                s_id = s['student_id']
                is_pres = (s_id in (detected_ids or {})) or (str(s_id) in detected_keys)
                status_str = "Present" if is_pres else "Absent"
                mark_str = "P" if is_pres else "A"

                attendance_results.append({
                    'Roll No': s['roll_no'],
                    'Student Name': s['name'],
                    'Mark': mark_str,
                    'Status': status_str,
                    'Detection Source': 'Photo 1' if is_pres else '-'
                })

                attendance_logs.append({
                    'student_id': s['student_id'],
                    'class_id': class_id,
                    'is_present': is_pres,
                    'timestamp': curr_ts
                })

            st.session_state.attendance_results = attendance_results
            st.session_state.attendance_logs = attendance_logs
            st.success("Analysis complete! Review the attendance below.")

    # DISPLAY REVIEW RESULTS IF AVAILABLE
    if st.session_state.attendance_results:
        st.write("")
        st.markdown("<h2 style='font-size: 1.4rem; font-weight: 700; color: #0F172A;'>📋 Review Attendance</h2>", unsafe_allow_html=True)

        res_df = pd.DataFrame(st.session_state.attendance_results)
        present_count = sum(1 for r in st.session_state.attendance_results if r['Mark'] == 'P')
        total_count = len(st.session_state.attendance_results)
        absent_count = total_count - present_count

        st.info(f"📊 **Attendance**: Total: {total_count} | Present (P): {present_count} | Absent (A): {absent_count}")

        st.dataframe(res_df, width="stretch", hide_index=True)

        excel_bytes = generate_excel_bytes(res_df, sheet_name="Attendance")
        clean_class_name = f"{chosen_std}_{chosen_div}".replace(" ", "_")
        time_str = datetime.now().strftime("%Y%m%d_%H%M")

        c_act1, c_act2, c_act3 = st.columns([1.2, 1.2, 1.0])
        with c_act1:
            if st.button("✅ Confirm & Save", type="primary", key="btn_confirm_att", width="stretch"):
                try:
                    create_attendance(st.session_state.attendance_logs)
                    st.success("Attendance saved successfully to database! 🎉")
                    st.session_state.attendance_results = None
                    st.session_state.attendance_logs = None
                    time.sleep(1)
                    st.rerun()
                except Exception as e:
                    st.error(f"Sync failed: {e}")

        with c_act2:
            st.download_button(
                "📥 Download Excel (.xlsx)",
                data=excel_bytes,
                file_name=f"Attendance_{clean_class_name}_{time_str}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="btn_dl_excel",
                width="stretch"
            )

        with c_act3:
            if st.button("🗑️ Discard", type="secondary", key="btn_discard_att", width="stretch"):
                st.session_state.attendance_results = None
                st.session_state.attendance_logs = None
                st.rerun()


# ================= SCREEN 4: ATTENDANCE HISTORY =================

def view_attendance_history():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    col_h1, col_h2 = st.columns([2.5, 1.0], vertical_alignment="center")
    with col_h1:
        st.markdown(
            """
            <div>
                <h1 style="font-size: 2.1rem; font-weight: 800; color: #0F172A; margin: 0; text-align: left;">Attendance History</h1>
                <p style="font-size: 0.92rem; color: #64748B; margin-top: 4px;">View previous attendance sessions and student records.</p>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col_h2:
        if st.button("🔄 Refresh", key="hist_btn_ref", type="secondary", width="stretch"):
            st.rerun()

    st.write("")

    sessions = get_attendance_sessions_for_teacher(teacher_id)

    # TABLE HEADER
    st.markdown(
        """
        <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 16px; padding: 12px 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.03);">
            <div style="display: flex; align-items: center; padding: 12px 0 14px 0; border-bottom: 1px solid #F1F5F9; font-size: 0.82rem; font-weight: 700; color: #64748B; text-transform: uppercase; letter-spacing: 0.5px;">
                <div style="flex: 1.8;">DATE</div>
                <div style="flex: 1.4;">CLASS</div>
                <div style="flex: 1.1;">DIVISION</div>
                <div style="flex: 1.4;">SESSION TIME</div>
                <div style="flex: 2.2; text-align: right;">ACTIONS</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    if not sessions:
        st.markdown(
            """
            <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 40px 20px; text-align: center; margin-top: 10px;">
                <div style="font-size: 2rem; margin-bottom: 8px;">📋</div>
                <div style="font-size: 1.1rem; font-weight: 700; color: #1E293B;">No attendance records found</div>
                <div style="font-size: 0.88rem; color: #64748B; margin-top: 4px;">Take your first attendance session to view history here.</div>
            </div>
            """,
            unsafe_allow_html=True
        )
        return

    # Render Sessions Rows
    for sess in sessions:
        with st.container():
            c_d, c_c, c_v, c_t, c_act = st.columns([1.8, 1.4, 1.1, 1.4, 2.2], vertical_alignment="center")

            with c_d:
                st.markdown(f"<span style='font-weight: 600; color: #334155; font-size: 0.92rem;'>📅 {sess['date_str']}</span>", unsafe_allow_html=True)

            with c_c:
                st.markdown(f"<span style='font-weight: 600; color: #334155; font-size: 0.92rem;'>{sess['standard']}</span>", unsafe_allow_html=True)

            with c_v:
                st.markdown(
                    f"<span style='background: #EFF6FF; color: #2563EB; border-radius: 9999px; padding: 3px 12px; font-weight: 700; font-size: 0.85rem;'>{sess['division_letter']}</span>",
                    unsafe_allow_html=True
                )

            with c_t:
                st.markdown(f"<span style='font-size: 0.9rem; color: #64748B;'>{sess['time_str']}</span>", unsafe_allow_html=True)

            with c_act:
                ca1, ca2, ca3 = st.columns(3)
                with ca1:
                    if st.button("👁️ View", key=f"btn_view_{sess['session_id']}", help="View session details"):
                        view_session_dialog(sess)
                with ca2:
                    # Prepare Excel bytes for session
                    sess_df = pd.DataFrame([
                        {
                            'Roll No': l['roll_no'],
                            'Student Name': l['student_name'],
                            'Mark': 'P' if l['is_present'] else 'A',
                            'Status': 'Present' if l['is_present'] else 'Absent',
                            'Date': sess['date_str'],
                            'Time': sess['time_str']
                        }
                        for l in sess['logs']
                    ])
                    sess_excel = generate_excel_bytes(sess_df, sheet_name="Session_Attendance")
                    st.download_button(
                        "📥 Excel",
                        data=sess_excel,
                        file_name=f"Attendance_{sess['standard']}_{sess['division_letter']}_{sess['ts_key']}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f"dl_sess_{sess['session_id']}"
                    )
                with ca3:
                    if st.button("🗑️ Delete", key=f"del_sess_{sess['session_id']}", help="Delete this session"):
                        delete_attendance_session(sess['class_id'], sess['ts_key'])
                        st.toast("Attendance session deleted.", icon="🗑️")
                        st.rerun()

            st.markdown("<hr style='margin: 0; border: none; border-top: 1px solid #F1F5F9;' />", unsafe_allow_html=True)


# ================= DIALOGS & MODALS =================

@st.dialog("➕ Add New Student")
def add_student_dialog():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    standards, divisions, _ = _get_teacher_standards_and_divisions(teacher_id)

    name = st.text_input("Full Name", placeholder="e.g. Rajput ayushi", key="dlg_add_name")
    roll = st.text_input("Roll Number", placeholder="e.g. 25", key="dlg_add_roll")

    c1, c2 = st.columns(2)
    with c1:
        sel_std = st.selectbox("Standard / Class", options=standards, key="dlg_add_std")
    with c2:
        sel_div = st.selectbox("Division", options=divisions, key="dlg_add_div")

    photo_opt = st.radio("Student Photo", ["Upload Image", "Take with Webcam"], horizontal=True)
    stu_img_file = None
    if photo_opt == "Upload Image":
        stu_img_file = st.file_uploader("Upload clear face photo", type=['jpg', 'jpeg', 'png'], key="dlg_add_file")
    else:
        stu_img_file = st.camera_input("Capture selfie", key="dlg_add_cam")

    if st.button("Register Student", type="primary", width="stretch", key="dlg_btn_save_stu"):
        if not name.strip():
            st.error("Please enter the student's full name.")
            return
        if not roll.strip():
            st.error("Please enter a roll number.")
            return
        if not stu_img_file:
            st.error("Please provide a student photo for Face Recognition.")
            return

        try:
            img = Image.open(stu_img_file)
            corrected_img = ImageOps.exif_transpose(img)
            img_np = np.array(corrected_img.convert('RGB'))

            embeddings = get_face_embeddings(img_np)
            if not embeddings:
                st.error("No clear face detected in the photo. Please use a well-lit front-facing portrait.")
                return

            face_emb = embeddings[0].tolist()
            class_id = _resolve_or_create_class_id(teacher_id, sel_std, sel_div)

            res, err = register_student_in_class(class_id, name.strip(), roll.strip(), face_emb)
            if err:
                st.error(err)
                return

            train_classifier()
            st.success(f"Student '{name.strip()}' registered successfully!")
            time.sleep(0.8)
            st.rerun()
        except Exception as e:
            st.error(f"Error registering student: {e}")


@st.dialog("✏️ Edit Student")
def edit_student_dialog(student):
    st.write(f"Editing student details for **{student['name']}**")
    new_name = st.text_input("Student Name", value=student['name'], key="edit_name_in")
    new_roll = st.text_input("Roll Number", value=student['roll_no'], key="edit_roll_in")

    if st.button("Save Changes", type="primary", width="stretch", key="btn_save_edit_stu"):
        if not new_name.strip() or not new_roll.strip():
            st.error("Name and Roll Number cannot be empty.")
            return

        ok = update_student_details(
            student_id=student['student_id'],
            name=new_name.strip(),
            roll_no=new_roll.strip(),
            class_id=student['class_id']
        )
        if ok:
            st.success("Student updated successfully!")
            time.sleep(0.6)
            st.rerun()
        else:
            st.error("Failed to update student.")


@st.dialog("📋 Session Attendance Details")
def view_session_dialog(session):
    st.write(f"### {session['standard']} — {session['division']} ({session['date_str']})")
    st.caption(f"Session Time: {session['time_str']} | Total: {session['total_count']} | Present: {session['present_count']}")

    rows = []
    for l in session['logs']:
        rows.append({
            'Roll No': l['roll_no'],
            'Student Name': l['student_name'],
            'Mark': 'P' if l['is_present'] else 'A',
            'Status': 'Present' if l['is_present'] else 'Absent'
        })

    df = pd.DataFrame(rows)
    st.dataframe(df, width="stretch", hide_index=True)


@st.dialog("⚙️ School Settings")
def school_settings_dialog():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    st.write("### School & Classroom Settings")
    st.text_input("Teacher Name", value=teacher.get('name', ''), disabled=True)
    st.text_input("Username / Email", value=teacher.get('username', ''), disabled=True)

    st.divider()
    st.write("#### Add New Classroom")
    new_std = st.text_input("Standard / Class", placeholder="e.g. Class 11", key="cfg_new_std")
    new_div = st.text_input("Division", placeholder="e.g. Division A", key="cfg_new_div")

    if st.button("Create Classroom", type="primary", width="stretch", key="cfg_btn_create_cls"):
        if not new_std.strip() or not new_div.strip():
            st.error("Please enter both Standard and Division.")
            return

        cid = _resolve_or_create_class_id(teacher_id, new_std.strip(), new_div.strip())
        if cid:
            st.success(f"Classroom '{new_std.strip()} — {new_div.strip()}' created successfully!")
            time.sleep(0.8)
            st.rerun()
        else:
            st.error("Could not create classroom.")


# ================= AUTH SCREEN =================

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

    # Centered Header with Brand Logo
    st.markdown(
        """
        <div style="display: flex; flex-direction: column; align-items: center; justify-content: center; margin-top: 25px; margin-bottom: 20px;">
            <div style="width: 58px; height: 58px; border-radius: 16px; background: #2563EB; display: flex; align-items: center; justify-content: center; box-shadow: 0 10px 25px rgba(37, 99, 235, 0.35);">
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M3 7V5a2 2 0 0 1 2-2h2"></path>
                    <path d="M17 3h2a2 2 0 0 1 2 2v2"></path>
                    <path d="M21 17v2a2 2 0 0 1-2 2h-2"></path>
                    <path d="M7 21H5a2 2 0 0 1-2-2v-2"></path>
                    <circle cx="9" cy="10" r="1.2" fill="white"></circle>
                    <circle cx="15" cy="10" r="1.2" fill="white"></circle>
                    <path d="M8.5 14c1.2 1.3 5.8 1.3 7 0"></path>
                </svg>
            </div>
            <h1 style="text-align: center; margin-top: 14px; margin-bottom: 2px; font-size: 2.3rem; font-weight: 800; font-family: 'Plus Jakarta Sans', sans-serif;">
                <span style="color: #0F172A;">Attend</span><span style="color: #2563EB;">AI</span>
            </h1>
            <p style="text-align: center; color: #64748B; font-size: 1.0rem; font-weight: 500; margin-top: 2px; margin-bottom: 8px;">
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
                <div style="font-size: 1.6rem; font-weight: 700; color: #0F172A; margin-bottom: 4px; font-family: 'Plus Jakarta Sans', sans-serif;">Welcome back</div>
                <div style="font-size: 0.95rem; color: #64748B; margin-bottom: 20px;">Sign in to continue to your AttendAI dashboard.</div>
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
                <div style="font-size: 1.6rem; font-weight: 700; color: #0F172A; margin-bottom: 4px; font-family: 'Plus Jakarta Sans', sans-serif;">Create an account</div>
                <div style="font-size: 0.95rem; color: #64748B; margin-bottom: 20px;">Sign up to start taking smart attendance with AttendAI.</div>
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
        <div style="text-align: center; font-size: 0.85rem; color: #94A3B8; margin-top: 30px; margin-bottom: 20px;">
            AttendAI &bull; Teacher Portal
        </div>
        """,
        unsafe_allow_html=True
    )


# Aliases
teacher_screen_login = teacher_auth_screen
teacher_screen_register = teacher_auth_screen
