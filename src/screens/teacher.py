"""
Lectra Teacher Portal — all screens.

Pages: Dashboard, Students, Take Attendance (multi-photo AI recognition with
manual verification queue), Reports & History. Auth screen included.
"""

import time
import uuid
from datetime import datetime

import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image, ImageOps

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
    update_student_details,
    update_student_face_embeddings,
)
from src.ui.base_layout import (
    style_dashboard_layout,
    style_base_layout,
    style_background_layout,
    page_header,
    stat_card,
    pill,
    avatar_html,
    empty_state,
    table_header,
    row_divider,
    TEXT,
    TEXT_BODY,
    TEXT_MUTED,
    PRIMARY,
    PRIMARY_SOFT,
    PRIMARY_BORDER,
)
from src.components.header import _get_logo_b64, header_home
from src.pipelines.face_pipeline import (
    run_session_analysis,
    extract_enrollment_embeddings,
    build_embedding_payload,
    CONFIDENT_SIMILARITY,
    REVIEW_SIMILARITY,
)
from src.utils.excel_export import generate_excel_bytes

MAX_PHOTOS = 5
RECOMMENDED_PHOTOS = 3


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
        view_history()


def _init_session_state():
    defaults = {
        'active_nav': 'dashboard',
        'selected_standard': 'Class 10',
        'selected_division': 'Division A',
        'att_session': None,
        'att_decisions': {},
        'att_editor_version': 0,
        'att_decision_snapshot': None,
        'show_add_student_dialog': False,
        'confirm_delete': None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _get_teacher_standards_and_divisions(teacher_id):
    classes = get_teacher_classes(teacher_id)
    standards_set, divisions_set = set(), set()

    for c in classes:
        std, div = parse_class_and_division(c.get('name', ''))
        standards_set.add(std)
        divisions_set.add(div)

    if not standards_set:
        standards_set = {'Class 10', 'Class 9', 'Class 8', 'Class 7'}
    if not divisions_set:
        divisions_set = {'Division A', 'Division B'}

    def std_sort(s):
        try:
            return int(''.join(filter(str.isdigit, s)))
        except Exception:
            return 999

    return (
        sorted(list(standards_set), key=std_sort, reverse=True),
        sorted(list(divisions_set)),
        classes,
    )


def _resolve_or_create_class_id(teacher_id, standard, division):
    classes = get_teacher_classes(teacher_id)
    std_clean = str(standard).strip().lower()
    div_clean = str(division).strip().lower()

    for c in classes:
        c_std, c_div = parse_class_and_division(c.get('name', ''))
        if c_std.strip().lower() == std_clean and c_div.strip().lower() == div_clean:
            return c.get('class_id') or c.get('subject_id')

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


# ================= SIDEBAR =================

def _render_sidebar():
    logo_b64 = _get_logo_b64()
    logo_src = f"data:image/png;base64,{logo_b64}" if logo_b64 else "logo.png"
    teacher = st.session_state.get('teacher_data', {})

    with st.sidebar:
        st.html(
            f"""
            <div style="display:flex; align-items:center; gap:12px; padding:4px 2px 18px 2px;">
                <div style="background:#020618; padding:7px 12px; border-radius:13px;
                            border:1px solid rgba(21,93,252,.35); display:flex;
                            align-items:center; justify-content:center;">
                    <img src="{logo_src}" height="30px" style="object-fit:contain;">
                </div>
                <div>
                    <div style="font-size:1.25rem; font-weight:800; color:{PRIMARY}; letter-spacing:.5px;">LECTRA</div>
                    <div style="font-size:.76rem; color:{TEXT_MUTED}; font-weight:600;">Smart Attendance</div>
                </div>
            </div>
            """
        )

        curr = st.session_state.active_nav
        nav_items = [
            ("Dashboard", "dashboard", "📊"),
            ("Students", "students", "👥"),
            ("Take Attendance", "attendance", "📸"),
            ("Reports & History", "history", "🕒"),
        ]
        for label, key, icon in nav_items:
            if st.button(f"{icon}  {label}", key=f"nav_{key}",
                         type="primary" if curr == key else "secondary", width="stretch"):
                st.session_state.active_nav = key
                st.rerun()

        st.divider()

        if st.button("⚙️  Settings", key="nav_settings", width="stretch"):
            school_settings_dialog()
        if st.button("🚪  Logout", key="nav_logout", width="stretch"):
            st.session_state.is_logged_in = False
            st.session_state.pop('teacher_data', None)
            st.session_state.pop('active_nav', None)
            st.toast("Signed out", icon="👋")
            st.rerun()

        st.divider()
        st.html(
            f"""
            <div style="display:flex; align-items:center; gap:10px;">
                {avatar_html(teacher.get('name', 'Teacher'), 34)}
                <div>
                    <div style="font-size:.85rem; font-weight:700; color:{TEXT};">{teacher.get('name', 'Teacher')}</div>
                    <div style="font-size:.72rem; color:{TEXT_MUTED};">{teacher.get('username', '')}</div>
                </div>
            </div>
            """
        )


# ================= PAGE 1: DASHBOARD =================

def _class_daily_stats(class_id, all_sessions):
    """Latest session stats + recent sessions for the selected class."""
    today_prefix = datetime.now().strftime("%Y-%m-%d")
    class_sessions = [s for s in all_sessions if s['class_id'] == class_id]
    today_sessions = [s for s in class_sessions if s['timestamp_raw'].startswith(today_prefix)]

    if today_sessions:
        latest = today_sessions[0]
        present = latest['present_count']
        total = latest['total_count']
        rate = round(present / total * 100) if total else 0
    else:
        present, total, rate = 0, 0, 0

    return present, total, rate, class_sessions


def view_dashboard():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    hour = datetime.now().hour
    greeting_time = "Good Morning" if hour < 12 else ("Good Afternoon" if hour < 17 else "Good Evening")

    standards, divisions, _ = _get_teacher_standards_and_divisions(teacher_id)

    col_head, col_ctrl = st.columns([1.5, 1.6], vertical_alignment="center")
    with col_head:
        st.html(
            f"""
            <div>
                <span style="font-size:.8rem;font-weight:600;color:{TEXT_MUTED};letter-spacing:.3px;">Teacher Portal</span>
                <h1 style="font-size:2rem;font-weight:800;color:{TEXT};margin:2px 0;">{greeting_time}, {teacher.get('name', 'Teacher')} 👋</h1>
                <p style="font-size:.92rem;color:{TEXT_MUTED};margin:0;">Here's what's happening with your classroom today.</p>
            </div>
            """
        )
    with col_ctrl:
        c_std, c_div, c_ref = st.columns([1.4, 1.4, 0.8], vertical_alignment="center")
        with c_std:
            std_idx = standards.index(st.session_state.selected_standard) if st.session_state.selected_standard in standards else 0
            st.session_state.selected_standard = st.selectbox(
                "Standard / Class", options=standards, index=std_idx,
                label_visibility="collapsed", key="dash_std")
        with c_div:
            div_idx = divisions.index(st.session_state.selected_division) if st.session_state.selected_division in divisions else 0
            st.session_state.selected_division = st.selectbox(
                "Division", options=divisions, index=div_idx,
                label_visibility="collapsed", key="dash_div")
        with c_ref:
            if st.button("🔄 Refresh", key="dash_btn_ref", width="stretch"):
                st.rerun()

    st.write("")

    class_id = _resolve_or_create_class_id(
        teacher_id, st.session_state.selected_standard, st.session_state.selected_division)
    enrolled_students = get_class_enrolled_students(class_id) if class_id else []
    total_class_students = len(enrolled_students)

    all_sessions = get_attendance_sessions_for_teacher(teacher_id)
    present_today, total_today, rate_today, class_sessions = _class_daily_stats(class_id, all_sessions)

    # Selected classroom banner
    st.html(
        f"""
        <div style="background:{PRIMARY_SOFT}; border:1px solid {PRIMARY_BORDER}; border-radius:16px;
                    padding:16px 24px; display:flex; justify-content:space-between; align-items:center;">
            <div>
                <div style="font-size:.72rem;font-weight:700;color:{PRIMARY};letter-spacing:.6px;text-transform:uppercase;">
                    Selected Classroom</div>
                <div style="font-size:1.3rem;font-weight:800;color:{TEXT};">
                    {st.session_state.selected_standard} — {st.session_state.selected_division}</div>
            </div>
            <div style="text-align:right;">
                <div style="font-size:.76rem;font-weight:600;color:{PRIMARY};">Students</div>
                <div style="font-size:1.7rem;font-weight:800;color:{TEXT};line-height:1;">{total_class_students}</div>
            </div>
        </div>
        """
    )
    st.write("")

    # KPI cards
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.html(stat_card("👥", "Registered", total_class_students, "In this classroom", "blue"))
    with k2:
        st.html(stat_card("✅", "Present Today", present_today, f"{total_today} records", "green"))
    with k3:
        st.html(stat_card("👤", "Absent Today", max(total_today - present_today, 0), "Latest session", "red"))
    with k4:
        st.html(stat_card("🎯", "Attendance Rate", f"{rate_today}%", "Today's session", "violet"))

    st.write("")

    # Face enrollment readiness alert
    problem_students = [s for s in enrolled_students if s.get('embedding_status') in ('legacy', 'missing', 'invalid')]
    if problem_students:
        legacy = [s for s in problem_students if s.get('embedding_status') == 'legacy']
        missing = [s for s in problem_students if s.get('embedding_status') != 'legacy']
        bits = []
        if legacy:
            bits.append(f"**{len(legacy)}** with old 128D face data that must be re-enrolled")
        if missing:
            bits.append(f"**{len(missing)}** without usable face photos")
        st.warning(
            "⚠️ Face enrollment incomplete: " + " and ".join(bits) +
            ". These students cannot be auto-recognized. ",
            icon="🧠",
        )
        if st.button("Open Students page to fix", key="dash_fix_faces", type="secondary"):
            st.session_state.active_nav = "students"
            st.rerun()

    # Attendance trend chart + quick actions
    col_chart, col_qa = st.columns([1.5, 1.0])
    with col_chart:
        st.html(f"<h3 style='margin:0 0 4px 0;'>Attendance Trend — {st.session_state.selected_standard} {st.session_state.selected_division}</h3>")
        st.caption("Rate per session (most recent 12)")
        if class_sessions:
            recent = sorted(class_sessions, key=lambda s: s['timestamp_raw'])[-12:]
            trend = pd.DataFrame({
                "Rate (%)": [round(s['present_count'] / s['total_count'] * 100, 1) if s['total_count'] else 0 for s in recent],
            }, index=[f"{s['date_str']}\n{s['time_str']}" for s in recent])
            st.bar_chart(trend, color=PRIMARY, height=280)
        else:
            empty_state("📈", "No sessions yet", "Take your first attendance to see the trend.")

    with col_qa:
        st.html("<h3 style='margin:0 0 4px 0;'>Quick Actions</h3>")
        with st.container(border=True):
            st.html(
                f"""
                <div style="width:42px;height:42px;border-radius:12px;background:{PRIMARY_SOFT};color:{PRIMARY};
                            display:flex;align-items:center;justify-content:center;font-size:1.25rem;
                            margin-bottom:10px;">📸</div>
                <div style="font-size:1.05rem;font-weight:700;color:{TEXT};margin-bottom:6px;">AI Attendance</div>
                <div style="font-size:.86rem;color:{TEXT_MUTED};line-height:1.5;margin-bottom:16px;">
                    Upload 3–5 classroom photos. SCRFD + ArcFace recognize enrolled students
                    automatically; uncertain matches go to manual review.</div>
                """
            )
            if st.button("Take Attendance  →", type="primary", key="dash_btn_take_att", width="stretch"):
                st.session_state.active_nav = "attendance"
                st.rerun()
            st.write("")
            if st.button("➕  Add New Student", key="dash_btn_quick_add", width="stretch",
                         help="Register student details and face photos"):
                st.session_state.active_nav = "students"
                st.session_state.show_add_student_dialog = True
                st.rerun()
            st.write("")
            if st.button("🕒  View Reports", key="dash_btn_quick_view", width="stretch"):
                st.session_state.active_nav = "history"
                st.rerun()


# ================= PAGE 2: STUDENTS =================

def view_students():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    if st.session_state.get('show_add_student_dialog'):
        st.session_state.show_add_student_dialog = False
        add_student_dialog()

    col_t1, col_t2 = st.columns([2.4, 1.1], vertical_alignment="center")
    with col_t1:
        page_header("Students", "Register students, manage roll numbers and face enrollment.")
    with col_t2:
        if st.button("➕ Add Student", type="primary", key="stu_btn_add_top", width="stretch"):
            add_student_dialog()

    st.write("")

    all_students = get_all_students_for_teacher(teacher_id)
    total_students = len(all_students)
    faces_ok = sum(1 for s in all_students if s.get('embedding_status') == 'ok')
    needs_attention = sum(1 for s in all_students if s.get('embedding_status') in ('legacy', 'missing', 'invalid'))
    unique_classes = len(set(s['class_badge'] for s in all_students))

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.html(stat_card("👥", "Total", total_students, "Across all classes", "blue"))
    with k2:
        st.html(stat_card("🧠", "Faces Ready", faces_ok, "512D ArcFace enrolled", "green"))
    with k3:
        st.html(stat_card("⚠️", "Needs Attention", needs_attention, "Re-enroll or add photo", "amber"))
    with k4:
        st.html(stat_card("🎓", "Classes", unique_classes, "Class divisions", "violet"))

    st.write("")

    search_query = st.text_input(
        "Search students",
        placeholder="🔍  Search by name, roll number or class…",
        label_visibility="collapsed",
        key="stu_search_input",
    ).strip().lower()

    filtered_students = all_students
    if search_query:
        filtered_students = [
            s for s in all_students
            if search_query in s['name'].lower()
            or search_query in str(s['roll_no']).lower()
            or search_query in s['class_badge'].lower()
        ]

    st.write("")

    # Confirm-delete banner
    pending = st.session_state.get('confirm_delete')
    if pending:
        st.error(
            f"Remove **{pending['name']}** (Roll {pending['roll_no']}) from "
            f"**{pending['class_badge']}**? Their attendance history stays in the database.",
            icon="🗑️",
        )
        cdy1, cdy2, _ = st.columns([1, 1, 2])
        with cdy1:
            if st.button("Yes, remove", key="btn_confirm_del_yes", type="primary"):
                unenroll_student_from_class(pending['student_id'], pending['class_id'])
                st.session_state.confirm_delete = None
                st.toast(f"Removed {pending['name']} from class", icon="🗑️")
                st.rerun()
        with cdy2:
            if st.button("Cancel", key="btn_confirm_del_no"):
                st.session_state.confirm_delete = None
                st.rerun()
        st.write("")

    if not filtered_students:
        empty_state("👥", "No students found",
                    "Click <b>➕ Add Student</b> above to register your first student with Face ID.")
        return

    table_header(["Student", "Roll No", "Class", "Face Status", "Actions"], [2.4, 1.0, 1.0, 1.4, 0.9])

    for s in filtered_students:
        emb_status = s.get('embedding_status', 'missing')
        if emb_status == 'ok':
            status_pill = pill("Registered", "green")
        elif emb_status == 'legacy':
            status_pill = pill("Re-enroll required", "red")
        elif emb_status == 'invalid':
            status_pill = pill("Invalid data", "red")
        else:
            status_pill = pill("No photo", "amber")

        with st.container():
            col_s, col_r, col_c, col_st, col_act = st.columns([2.4, 1.0, 1.0, 1.4, 0.9], vertical_alignment="center")
            with col_s:
                st.html(
                    f"""
                    <div style="display:flex;align-items:center;gap:12px;padding:6px 0;">
                        {avatar_html(s['name'])}
                        <div>
                            <div style="font-weight:700;color:{TEXT};font-size:.95rem;">{s['name']}</div>
                            <div style="font-size:.78rem;color:{TEXT_MUTED};">{s['class_name']}</div>
                        </div>
                    </div>
                    """
                )
            with col_r:
                st.html(f"<span style='font-weight:600;color:{TEXT_BODY};font-size:.92rem;'>{s['roll_no']}</span>")
            with col_c:
                st.html(pill(s['class_badge'], "slate"))
            with col_st:
                st.html(status_pill)
            with col_act:
                ca1, ca2 = st.columns(2)
                with ca1:
                    if st.button("✏️", key=f"btn_edit_{s['student_id']}_{s['class_id']}", help="Edit student"):
                        edit_student_dialog(s)
                with ca2:
                    if st.button("🗑️", key=f"btn_del_{s['student_id']}_{s['class_id']}", help="Remove from class"):
                        st.session_state.confirm_delete = s
                        st.rerun()
            row_divider()


# ================= STUDENT DIALOGS =================

def _pick_student_images(prefix, allow_camera=True):
    """Uploader/camera pair used by add & edit dialogs. Returns (list_of_PIL_images, labels)."""
    images, labels = [], []
    mode = st.radio(
        "Face photos", ["Upload photos", "Use camera"] if allow_camera else ["Upload photos"],
        horizontal=True, key=f"{prefix}_mode", label_visibility="collapsed",
    )
    if mode == "Use camera":
        cam = st.camera_input("Capture a clear, front-facing portrait", key=f"{prefix}_cam")
        if cam:
            images = [cam]
            labels = ["Camera capture"]
    else:
        files = st.file_uploader(
            f"Upload 1–{MAX_PHOTOS} clear face photos (3+ recommended — one per photo)",
            type=['jpg', 'jpeg', 'png'],
            accept_multiple_files=True,
            key=f"{prefix}_files",
        )
        if files:
            images = files[:MAX_PHOTOS]
            labels = [f.name for f in images]
        if files and len(files) > MAX_PHOTOS:
            st.warning(f"Only the first {MAX_PHOTOS} photos will be used.", icon="⚠️")
    return images, labels


@st.dialog("➕ Add New Student")
def add_student_dialog():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')
    standards, divisions, _ = _get_teacher_standards_and_divisions(teacher_id)

    name = st.text_input("Full Name", placeholder="e.g. Rajput Ayushi", key="dlg_add_name")
    roll = st.text_input("Roll Number", placeholder="e.g. 25", key="dlg_add_roll")

    c1, c2 = st.columns(2)
    with c1:
        sel_std = st.selectbox("Standard / Class", options=standards, key="dlg_add_std")
    with c2:
        sel_div = st.selectbox("Division", options=divisions, key="dlg_add_div")

    st.caption("💡 Upload **3–5 photos** from slightly different angles/distance for best recognition accuracy.")
    images, labels = _pick_student_images("dlg_add", allow_camera=True)

    if st.button("Register Student", type="primary", width="stretch", key="dlg_btn_save_stu"):
        if not name.strip():
            st.error("Please enter the student's full name.")
            return
        if not roll.strip():
            st.error("Please enter a roll number.")
            return
        if not images:
            st.error("Please provide at least one face photo.")
            return

        try:
            pil_images = []
            for f in images:
                img = Image.open(f)
                pil_images.append(np.array(ImageOps.exif_transpose(img).convert('RGB')))

            with st.spinner("Extracting 512D face embeddings…"):
                embeddings, statuses = extract_enrollment_embeddings(pil_images)

            for st_ok in statuses:
                if not st_ok['ok']:
                    st.warning(f"Photo {st_ok['photo']}: {st_ok['reason']}", icon="⚠️")

            if not embeddings:
                st.error("No usable face photo. Use a well-lit, front-facing portrait where the face is sharp and large.")
                return

            payload = build_embedding_payload(embeddings)
            class_id = _resolve_or_create_class_id(teacher_id, sel_std, sel_div)

            res, err = register_student_in_class(class_id, name.strip(), roll.strip(), payload)
            if err:
                st.error(err)
                return

            st.success(f"Student '{name.strip()}' registered with {len(embeddings)} face photo(s)!")
            time.sleep(0.9)
            st.rerun()
        except Exception as e:
            st.error(f"Error registering student: {e}")


@st.dialog("✏️ Edit Student")
def edit_student_dialog(student):
    st.write(f"Editing **{student['name']}** — Roll {student['roll_no']}, {student['class_badge']}")

    new_name = st.text_input("Student Name", value=student['name'], key="edit_name_in")
    new_roll = st.text_input("Roll Number", value=student['roll_no'], key="edit_roll_in")

    emb_status = student.get('embedding_status', 'missing')
    if emb_status == 'legacy':
        st.warning("This student still has old 128D face data. Re-enroll below to enable AI recognition.", icon="🧠")
    elif emb_status == 'missing':
        st.warning("No face photos yet — recognition will skip this student.", icon="🧠")

    st.caption("Optionally upload new face photos to re-enroll (replaces existing face data).")
    images, _ = _pick_student_images("dlg_edit", allow_camera=False)

    if st.button("Save Changes", type="primary", width="stretch", key="btn_save_edit_stu"):
        if not new_name.strip() or not new_roll.strip():
            st.error("Name and Roll Number cannot be empty.")
            return
        ok = update_student_details(
            student_id=student['student_id'],
            name=new_name.strip(),
            roll_no=new_roll.strip(),
            class_id=student['class_id'],
        )
        if not ok:
            st.error("Failed to update student.")
            return

        if images:
            try:
                pil_images = []
                for f in images:
                    img = Image.open(f)
                    pil_images.append(np.array(ImageOps.exif_transpose(img).convert('RGB')))
                with st.spinner("Extracting 512D face embeddings…"):
                    embeddings, _ = extract_enrollment_embeddings(pil_images)
                if not embeddings:
                    st.error("No usable face in the new photos — face data left unchanged.")
                    return
                update_student_face_embeddings(student['student_id'], build_embedding_payload(embeddings))
                st.success(f"Updated details and re-enrolled {len(embeddings)} face photo(s)!")
            except Exception as e:
                st.error(f"Details saved but face update failed: {e}")
        else:
            st.success("Student updated successfully!")
        time.sleep(0.7)
        st.rerun()


# ================= PAGE 3: TAKE ATTENDANCE =================

def _analysis_metrics(result):
    m1, m2, m3, m4, m5 = st.columns(5)
    with m1:
        st.html(stat_card("🖼️", "Photos Used", result['photos_processed'], "", "blue"))
    with m2:
        st.html(stat_card("🙂", "Faces Detected", result['faces_detected'], "", "violet"))
    with m3:
        st.html(stat_card("✅", "Auto Present", len(result['present']), "Confident match", "green"))
    with m4:
        st.html(stat_card("🔍", "Needs Review", len(result['review']), "Verify manually", "amber"))
    with m5:
        st.html(stat_card("❓", "Unmatched", len(result['unknown_faces']), "No enrolled match", "red"))


def _render_verification_queue(result):
    """Uncertain matches: teacher confirms or ignores each one."""
    decisions = st.session_state.att_decisions
    enrolled = st.session_state.get('att_enrolled_students', [])
    name_by_id = {s['student_id']: s['name'] for s in enrolled}
    roll_by_id = {s['student_id']: s['roll_no'] for s in enrolled}

    st.write("")
    st.html("<h3 style='margin:0 0 2px 0;'>🔍 Manual Verification Queue</h3>")
    st.caption(
        f"Faces that matched between similarity {REVIEW_SIMILARITY} and {CONFIDENT_SIMILARITY} "
        "(cosine). Confirm only when you can visually recognize the student — accuracy first."
    )

    for entry in result['review']:
        sid = entry['student_id']
        name = name_by_id.get(sid, f"Student {sid}")
        roll = roll_by_id.get(sid, "—")
        crop_rgb = None
        if entry.get('crop') is not None:
            crop_rgb = cv2_bgr_to_rgb(entry['crop'])

        with st.container(border=True):
            c_img, c_info, c_act = st.columns([0.7, 2.0, 1.6], vertical_alignment="center")
            with c_img:
                if crop_rgb is not None:
                    st.image(crop_rgb, width=120)
                else:
                    st.html(pill("no crop", "slate"))
            with c_info:
                st.html(
                    f"<b>{name}</b> — Roll {roll} &nbsp;&nbsp;"
                    + pill(f"similarity {entry['similarity']:.3f}", "blue")
                    + " &nbsp;" + pill(f"photo {entry['photo']}", "slate")
                )
                st.caption("Best guess by AI — please verify visually before confirming.")
            with c_act:
                if decisions.get(sid):
                    st.html(pill("Marked Present", "green"))
                    if st.button("↩ Undo", key=f"rev_undo_{sid}", width="stretch"):
                        decisions.pop(sid, None)
                        st.session_state.att_editor_version += 1
                        st.rerun()
                else:
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.button("✅ Present", key=f"rev_yes_{sid}", type="primary", width="stretch"):
                            decisions[sid] = True
                            st.session_state.att_editor_version += 1
                            st.rerun()
                    with b2:
                        if st.button("✖ Ignore", key=f"rev_no_{sid}", width="stretch"):
                            decisions[sid] = False
                            st.session_state.att_editor_version += 1
                            st.rerun()


def cv2_bgr_to_rgb(crop_bgr):
    import cv2
    return cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB) if crop_bgr is not None else None


def _render_unknown_faces(result):
    if not result['unknown_faces']:
        return
    with st.expander(f"❓ Unmatched faces ({len(result['unknown_faces'])}) — not enrolled or below review threshold"):
        st.caption("These faces did not match any enrolled student at the review threshold. Add them to the class if they should be recognized.")
        cols = st.columns(6)
        for i, u in enumerate(result['unknown_faces']):
            with cols[i % 6]:
                crop = cv2_bgr_to_rgb(u.get('crop'))
                if crop is not None:
                    st.image(crop, width=96)
                    st.caption(f"Photo {u['photo']}")


def view_attendance():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    page_header(
        "Take Attendance",
        "Upload 3–5 classroom photos — AI recognizes enrolled students; uncertain matches wait for your confirmation.",
        badge="AI Recognition",
    )
    st.write("")

    standards, divisions, _ = _get_teacher_standards_and_divisions(teacher_id)

    with st.container(border=True):
        st.markdown("##### 🎓 Class Details")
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
    st.session_state.att_enrolled_students = enrolled_students
    candidates = [s for s in enrolled_students if s.get('embedding_status') == 'ok']

    chips = (
        f"**{len(enrolled_students)}** enrolled · **{len(candidates)}** face-ready"
        + (f" · **{len(enrolled_students) - len(candidates)}** need re-enrollment" if len(enrolled_students) > len(candidates) else "")
    )
    st.info(f"Recognition scope: {chosen_std} — {chosen_div} · {chips}", icon="🎯")
    if not candidates and enrolled_students:
        st.error("No students in this class have usable 512D face data. Re-enroll faces on the Students page first.")
        return

    st.write("")

    # ---- Photo input card ----
    with st.container(border=True):
        st.markdown("##### 📷 Classroom Photos")
        mode = st.radio("Input Source", ["Upload photos", "Use camera"], horizontal=True, label_visibility="collapsed")

        images_source = []
        if mode == "Upload photos":
            images_source = st.file_uploader(
                f"Upload up to {MAX_PHOTOS} classroom photos ({RECOMMENDED_PHOTOS}+ recommended for reliable aggregation)",
                type=['jpg', 'jpeg', 'png'],
                accept_multiple_files=True,
                key="att_file_upload",
            )
            if images_source and len(images_source) > MAX_PHOTOS:
                st.error(f"Please upload at most {MAX_PHOTOS} photos per session.")
                images_source = []
        else:
            cam = st.camera_input("Capture a classroom photo", key="att_cam_upload")
            if cam:
                images_source = [cam]
                st.caption("Camera captures one photo at a time — upload mode with 3–5 photos gives better coverage.")

        if images_source:
            thumbs = st.columns(min(len(images_source), 5))
            for i, f in enumerate(images_source):
                with thumbs[i % 5]:
                    st.image(f, width=130, caption=f"Photo {i + 1}")

        st.write("")
        run_analysis = st.button(
            "🤖 Run AI Recognition", type="primary", key="btn_run_analysis", width="stretch",
            disabled=not images_source,
        )

    if run_analysis:
        if not images_source:
            st.error("Please upload or capture a classroom photo first.")
            return
        if not candidates:
            st.warning("No face-ready students enrolled in this class — add or re-enroll students first.", icon="⚠️")
            return
        if len(images_source) < RECOMMENDED_PHOTOS:
            st.warning(
                f"Only {len(images_source)} photo(s) — {RECOMMENDED_PHOTOS}–{MAX_PHOTOS} photos improve coverage "
                "of students looking away or faces too small in one shot.", icon="⚠️")

        pil_images = []
        for f in images_source:
            img = Image.open(f)
            pil_images.append(np.array(ImageOps.exif_transpose(img).convert('RGB')))

        progress = st.progress(0.0, text="Preparing recognition models…")

        def _progress_cb(i, total, _idx):
            frac = min((i + 1) / max(total, 1), 1.0)
            progress.progress(frac, text=f"Analyzing photo {i + 1} of {total}…")

        with st.spinner("Running SCRFD detection + ArcFace recognition…"):
            result = run_session_analysis(pil_images, candidates, progress_cb=_progress_cb)

        result['class_id'] = class_id
        result['class_label'] = f"{chosen_std} — {chosen_div}"
        st.session_state.att_session = result
        st.session_state.att_decisions = {}
        st.session_state.att_editor_version += 1
        st.toast("Recognition finished — review the results below.", icon="🤖")

    # ---- Results ----
    result = st.session_state.get('att_session')
    if not result:
        return

    st.write("")
    st.html("<h2 style='font-size:1.35rem;font-weight:700;color:%s;'>📋 Review & Confirm Attendance</h2>" % TEXT)
    _analysis_metrics(result)

    if result['errors']:
        for err in result['errors'][:5]:
            st.caption(f"⚠️ {err}")

    st.write("")
    st.html("##### ✅ Confident Matches — auto-marked present")
    if result['present']:
        enrolled_now = st.session_state.get('att_enrolled_students', [])
        info_by_id = {s['student_id']: s for s in enrolled_now}
        rows = []
        for sid, m in result['present'].items():
            s = info_by_id.get(sid, {})
            rows.append({
                'Roll No': s.get('roll_no', '—'),
                'Student Name': s.get('name', f"Student {sid}"),
                'Similarity': f"{m['similarity']:.3f}",
                'Photo': m['photo'],
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.caption("No confident matches (similarity ≥ %.2f). Review the queue below — accuracy is prioritized over coverage." % CONFIDENT_SIMILARITY)

    _render_verification_queue(result)
    _render_unknown_faces(result)

    if result.get('rejected'):
        reasons = {}
        for rj in result['rejected']:
            reasons[rj['reason']] = reasons.get(rj['reason'], 0) + 1
        with st.expander(f"🚫 Filtered by quality checks ({len(result['rejected'])} faces)"):
            for reason, n in reasons.items():
                st.caption(f"• {reason}: {n}")

    st.write("")

    # ---- Final editable table ----
    st.html("##### 📝 Final Attendance Sheet")
    st.caption("Adjust any mark before saving. Status shows how each mark was decided.")

    enrolled_now = st.session_state.get('att_enrolled_students', [])
    decisions = st.session_state.att_decisions
    present_ids = set(result['present'].keys())

    rows = []
    for s in sorted(enrolled_now, key=_roll_sort_key):
        sid = s['student_id']
        if sid in present_ids:
            mark, status, source = "P", "Auto-recognized", f"AI photo {result['present'][sid]['photo']} (sim {result['present'][sid]['similarity']:.3f})"
        elif decisions.get(sid) is True:
            mark, status, source = "P", "Verified by you", "Manual verification"
        elif sid in [e['student_id'] for e in result['review']]:
            mark, status, source = "A", "Review — ignored", f"Uncertain (sim {max((e['similarity'] for e in result['review'] if e['student_id'] == sid), default=0):.3f})"
        else:
            mark, status, source = "A", "Absent", "—"
        rows.append({
            "Roll No": s['roll_no'],
            "Student Name": s['name'],
            "Mark": mark,
            "Status": status,
            "Detection Source": source,
            "Student ID": sid,
        })

    version = st.session_state.att_editor_version
    edited = st.data_editor(
        pd.DataFrame(rows),
        key=f"att_final_editor_{version}",
        hide_index=True,
        width="stretch",
        column_config={
            "Roll No": st.column_config.TextColumn("Roll No", disabled=True),
            "Student Name": st.column_config.TextColumn("Student Name", disabled=True),
            "Mark": st.column_config.SelectboxColumn("Mark", options=["P", "A"], required=True),
            "Status": st.column_config.TextColumn("Status", disabled=True),
            "Detection Source": st.column_config.TextColumn("Detection Source", disabled=True),
            "Student ID": st.column_config.NumberColumn("Student ID", disabled=True),
        },
    )
    st.session_state.att_final_df = edited

    st.write("")
    c_act1, c_act2, c_act3 = st.columns([1.1, 1.1, 0.9])
    clean_class_name = result.get('class_label', 'class').replace(" ", "_")
    time_str = datetime.now().strftime("%Y%m%d_%H%M")

    with c_act1:
        if st.button("💾 Confirm & Save", type="primary", key="btn_confirm_att", width="stretch"):
            try:
                ts = datetime.now().isoformat()
                logs = [
                    {
                        'student_id': int(r['Student ID']),
                        'class_id': result['class_id'],
                        'is_present': str(r['Mark']).strip().upper() == 'P',
                        'timestamp': ts,
                    }
                    for _, r in edited.iterrows()
                ]
                create_attendance(logs)
                saved_present = sum(1 for l in logs if l['is_present'])
                st.success(f"Attendance saved — {saved_present} present / {len(logs)} students.")
                st.session_state.att_session = None
                st.session_state.att_decisions = {}
                st.session_state.att_final_df = None
                time.sleep(1)
                st.rerun()
            except Exception as e:
                st.error(f"Save failed: {e}")

    with c_act2:
        export_df = edited.drop(columns=["Student ID"], errors="ignore")
        st.download_button(
            "📥 Download Excel (.xlsx)",
            data=generate_excel_bytes(export_df, sheet_name="Attendance"),
            file_name=f"Attendance_{clean_class_name}_{time_str}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="btn_dl_excel",
            width="stretch",
        )

    with c_act3:
        if st.button("🗑️ Discard Session", key="btn_discard_att", width="stretch"):
            st.session_state.att_session = None
            st.session_state.att_decisions = {}
            st.session_state.att_final_df = None
            st.rerun()


def _roll_sort_key(s):
    try:
        return (0, int(s['roll_no']))
    except (ValueError, TypeError):
        return (1, str(s['roll_no']))


# ================= PAGE 4: REPORTS & HISTORY =================

def view_history():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    col_h1, col_h2 = st.columns([2.4, 1.0], vertical_alignment="center")
    with col_h1:
        page_header("Reports & History", "Every recorded session with rates, filters and Excel export.", badge="Reports")
    with col_h2:
        if st.button("🔄 Refresh", key="hist_btn_ref", width="stretch"):
            st.rerun()

    st.write("")

    sessions = get_attendance_sessions_for_teacher(teacher_id)

    if not sessions:
        empty_state("📋", "No attendance records yet",
                    "Take your first attendance session — it will appear here with full history and exports.")
        return

    # Filters
    class_names = sorted(set(s.get('class_name') or f"{s.get('standard')} — {s.get('division')}" for s in sessions))
    f1, f2, _ = st.columns([1.4, 1.4, 1.4])
    with f1:
        selected_class = st.selectbox("Filter by class", options=["All Classes"] + class_names, key="hist_class_filter")
    with f2:
        limit = st.selectbox("Show", options=["All sessions", "Last 10", "Last 25"], index=1, key="hist_limit")

    filtered = sessions
    if selected_class != "All Classes":
        filtered = [s for s in sessions if (s.get('class_name') or f"{s.get('standard')} — {s.get('division')}") == selected_class]
    if limit != "All sessions":
        n = int(limit.split()[-1])
        filtered = filtered[:n]

    # KPIs
    rates = [round(s['present_count'] / s['total_count'] * 100, 1) for s in filtered if s['total_count']]
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.html(stat_card("🗂️", "Sessions", len(filtered), "", "blue"))
    with k2:
        avg_rate = round(sum(rates) / len(rates), 1) if rates else 0
        st.html(stat_card("📊", "Avg Rate", f"{avg_rate}%", "", "violet"))
    with k3:
        best = max(rates) if rates else 0
        st.html(stat_card("🏆", "Best Rate", f"{best}%", "", "green"))
    with k4:
        total_logs = sum(s['total_count'] for s in filtered)
        st.html(stat_card("🧾", "Records", total_logs, "", "amber"))

    st.write("")
    st.html("##### 📈 Attendance rate per session")
    if filtered:
        chart_data = pd.DataFrame({
            "Rate (%)": rates,
        }, index=[f"{s['date_str']} {s['time_str']}" for s in filtered if s['total_count']])
        if len(chart_data):
            st.bar_chart(chart_data, color=PRIMARY, height=240)
        else:
            st.caption("No sessions with students recorded yet.")
    st.write("")

    # Sessions table
    table_header(["Date", "Class", "Present / Total", "Session Time", "Actions"], [1.6, 1.6, 1.4, 1.2, 2.0])
    for sess in filtered:
        rate = round(sess['present_count'] / sess['total_count'] * 100) if sess['total_count'] else 0
        rate_tone = "green" if rate >= 75 else ("amber" if rate >= 50 else "red")
        with st.container():
            c_d, c_c, c_v, c_t, c_act = st.columns([1.6, 1.6, 1.4, 1.2, 2.0], vertical_alignment="center")
            with c_d:
                st.html(f"<span style='font-weight:600;color:{TEXT_BODY};font-size:.92rem;'>📅 {sess['date_str']}</span>")
            with c_c:
                st.html(
                    f"<span style='font-weight:600;color:{TEXT_BODY};font-size:.9rem;'>{sess['standard']}</span> "
                    + pill(sess['division_letter'], "blue")
                )
            with c_v:
                st.html(
                    pill(f"{sess['present_count']}/{sess['total_count']} · {rate}%", rate_tone)
                )
            with c_t:
                st.html(f"<span style='font-size:.9rem;color:{TEXT_MUTED};'>{sess['time_str']}</span>")
            with c_act:
                ca1, ca2, ca3 = st.columns(3)
                with ca1:
                    if st.button("👁 View", key=f"btn_view_{sess['session_id']}", help="View session details"):
                        view_session_dialog(sess)
                with ca2:
                    sess_df = pd.DataFrame([
                        {
                            'Roll No': l['roll_no'],
                            'Student Name': l['student_name'],
                            'Mark': 'P' if l['is_present'] else 'A',
                            'Status': 'Present' if l['is_present'] else 'Absent',
                            'Date': sess['date_str'],
                            'Time': sess['time_str'],
                        }
                        for l in sess['logs']
                    ])
                    st.download_button(
                        "📥 Excel",
                        data=generate_excel_bytes(sess_df, sheet_name="Session_Attendance"),
                        file_name=f"Attendance_{sess['standard']}_{sess['division_letter']}_{sess['ts_key']}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f"dl_sess_{sess['session_id']}",
                    )
                with ca3:
                    if st.button("🗑 Delete", key=f"del_sess_{sess['session_id']}", help="Delete this session"):
                        delete_attendance_session(sess['class_id'], sess['ts_key'])
                        st.toast("Attendance session deleted.", icon="🗑️")
                        st.rerun()
            row_divider()


@st.dialog("📋 Session Details")
def view_session_dialog(session):
    st.html(
        f"### {session['standard']} — {session['division']}"
        f"<div style='font-size:.85rem;color:{TEXT_MUTED};'>{session['date_str']} · {session['time_str']}</div>"
    )
    st.html(
        pill(f"Present {session['present_count']}", "green") + "  " +
        pill(f"Absent {session['total_count'] - session['present_count']}", "red") + "  " +
        pill(f"Total {session['total_count']}", "slate")
    )
    rows = [
        {
            'Roll No': l['roll_no'],
            'Student Name': l['student_name'],
            'Mark': 'P' if l['is_present'] else 'A',
            'Status': 'Present' if l['is_present'] else 'Absent',
        }
        for l in session['logs']
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


@st.dialog("⚙️ Settings")
def school_settings_dialog():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    st.markdown("##### Teacher Account")
    st.text_input("Teacher Name", value=teacher.get('name', ''), disabled=True)
    st.text_input("Username / Email", value=teacher.get('username', ''), disabled=True)

    st.divider()
    st.markdown("##### Add New Classroom")
    new_std = st.text_input("Standard / Class", placeholder="e.g. Class 11", key="cfg_new_std")
    new_div = st.text_input("Division", placeholder="e.g. Division A", key="cfg_new_div")
    if st.button("Create Classroom", type="primary", width="stretch", key="cfg_btn_create_cls"):
        if not new_std.strip() or not new_div.strip():
            st.error("Please enter both Standard and Division.")
            return
        cid = _resolve_or_create_class_id(teacher_id, new_std.strip(), new_div.strip())
        if cid:
            st.success(f"Classroom '{new_std.strip()} — {new_div.strip()}' created!")
            time.sleep(0.8)
            st.rerun()
        else:
            st.error("Could not create classroom.")

    st.divider()
    st.markdown("##### Recognition Configuration")
    st.caption(
        f"Model: InsightFace **buffalo_l** — SCRFD det_10g detector + ArcFace w600k_r50 (512D embeddings, cosine similarity)\n\n"
        f"• Auto-present threshold: similarity ≥ **{CONFIDENT_SIMILARITY}**\n\n"
        f"• Manual review window: **{REVIEW_SIMILARITY}–{CONFIDENT_SIMILARITY}**\n\n"
        f"• Below {REVIEW_SIMILARITY}: face treated as unmatched\n\n"
        f"• Quality filters: detection score ≥ 0.5, min face 36 px, blur & lighting checks\n\n"
        f"• Tiling: automatic second pass with 25 % overlap for small/distant faces in large photos"
    )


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
    header_home()

    if 'teacher_auth_mode' not in st.session_state:
        st.session_state.teacher_auth_mode = 'login'

    col_l, col_center, col_r = st.columns([1, 1.3, 1])
    with col_center:
        with st.container(border=True):
            if st.session_state.teacher_auth_mode == 'login':
                st.html(
                    f"""
                    <div style="margin-bottom:18px;">
                        <div style="font-size:1.5rem;font-weight:800;color:{TEXT};margin-bottom:4px;">Welcome back</div>
                        <div style="font-size:.92rem;color:{TEXT_MUTED};">Sign in to continue to your Lectra dashboard.</div>
                    </div>
                    """
                )
                login_user = st.text_input("Email address or username", placeholder="teacher@example.com", key="t_login_user")
                login_pass = st.text_input("Password", type="password", placeholder="Enter your password", key="t_login_pass")
                st.write("")
                if st.button("Sign in", type="primary", width="stretch", key="t_btn_signin"):
                    if not login_user.strip() or not login_pass:
                        st.error("Please enter both username/email and password.")
                    elif login_teacher(login_user.strip(), login_pass):
                        st.toast("Signed in successfully", icon="🎉")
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
                st.html(
                    f"""
                    <div style="margin-bottom:18px;">
                        <div style="font-size:1.5rem;font-weight:800;color:{TEXT};margin-bottom:4px;">Create an account</div>
                        <div style="font-size:.92rem;color:{TEXT_MUTED};">Sign up to start taking smart attendance with Lectra.</div>
                    </div>
                    """
                )
                reg_name = st.text_input("Full Name", placeholder="e.g. Prof. John Doe", key="t_reg_name")
                reg_user = st.text_input("Email address or username", placeholder="teacher@example.com", key="t_reg_user")
                reg_pass = st.text_input("Password", type="password", placeholder="Enter password", key="t_reg_pass")
                reg_conf = st.text_input("Confirm Password", type="password", placeholder="Confirm password", key="t_reg_conf")
                st.write("")
                if st.button("Create account", type="primary", width="stretch", key="t_btn_signup"):
                    success, message = register_teacher(reg_user.strip(), reg_name.strip(), reg_pass, reg_conf)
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

    st.html(
        f"""
        <div style="text-align:center;font-size:.82rem;color:{TEXT_MUTED};margin-top:28px;margin-bottom:16px;">
            Lectra &bull; Smart Attendance System &bull; SCRFD + ArcFace face recognition
        </div>
        """
    )


# Aliases
teacher_screen_login = teacher_auth_screen
teacher_screen_register = teacher_auth_screen

