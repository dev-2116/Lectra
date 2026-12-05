"""
શ્રી ભીલવણ પ્રાથમિક શાળા — શિક્ષક પોર્ટલ (બધી સ્ક્રીન્સ).

વિભાગો: ડેશબોર્ડ, વિદ્યાર્થીઓ, હાજરી પૂરો (AI ફેસ રેકગ્નિશન + મેન્યુઅલ વેરિફિકેશન),
અહેવાલ અને ઇતિહાસ. લૉગઇન અને નોંધણી સ્ક્રીન સમાવિષ્ટ.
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
    get_database_status,
    get_sms_notifications_for_teacher,
    get_session_sms_summary_map,
)
from src.services.sms_service import (
    validate_and_normalize_indian_mobile,
    mask_mobile_number,
    notify_absent_students_for_session,
    retry_sms_notification_entry,
    get_sms_config,
    is_sms_configured,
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
from src.components.header import header_home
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
    elif active_tab == 'notifications':
        view_notifications()


def _init_session_state():
    defaults = {
        'active_nav': 'dashboard',
        'selected_standard': 'ધોરણ 1',
        'selected_division': 'વર્ગ અ',
        'att_session': None,
        'att_decisions': {},
        'att_editor_version': 0,
        'att_decision_snapshot': None,
        'att_saved_banner': None,
        'att_notif_summary': None,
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
        standards_set = {'ધોરણ 1', 'ધોરણ 2', 'ધોરણ 3', 'ધોરણ 4', 'ધોરણ 5', 'ધોરણ 6', 'ધોરણ 7', 'ધોરણ 8'}
    if not divisions_set:
        divisions_set = {'વર્ગ અ', 'વર્ગ બ'}

    def std_sort(s):
        try:
            digits = ''.join(filter(str.isdigit, s))
            return int(digits) if digits else 999
        except Exception:
            return 999

    return (
        sorted(list(standards_set), key=std_sort),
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
    std_num = ''.join(filter(str.isdigit, clean_std_name)) or '1'
    auto_code = f"STD{std_num}{div_let}{uuid.uuid4().hex[:3]}".upper()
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
    teacher = st.session_state.get('teacher_data', {})

    with st.sidebar:
        st.html(
            f"""
            <div style="display:flex; align-items:center; gap:12px; padding:4px 2px 18px 2px;">
                <div style="background:#155DFC; color:white; width:44px; height:44px; border-radius:13px;
                            display:flex; align-items:center; justify-content:center; font-size:1.5rem;
                            box-shadow:0 3px 10px rgba(21,93,252,.25); flex-shrink:0;">
                    🏫
                </div>
                <div>
                    <div style="font-size:1.02rem; font-weight:800; color:{PRIMARY}; line-height:1.2;">
                        શ્રી ભીલવણ પ્રાથમિક શાળા
                    </div>
                    <div style="font-size:.76rem; color:{TEXT_MUTED}; font-weight:600;">
                        સ્માર્ટ હાજરી પત્રક
                    </div>
                </div>
            </div>
            """
        )

        curr = st.session_state.active_nav
        nav_items = [
            ("ડેશબોર્ડ", "dashboard", "📊"),
            ("વિદ્યાર્થીઓ", "students", "👥"),
            ("હાજરી પૂરો", "attendance", "📸"),
            ("અહેવાલ અને ઇતિહાસ", "history", "🕒"),
            ("SMS સૂચનાઓ", "notifications", "📩"),
        ]
        for label, key, icon in nav_items:
            if st.button(f"{icon}  {label}", key=f"nav_{key}",
                         type="primary" if curr == key else "secondary", width="stretch"):
                st.session_state.active_nav = key
                st.rerun()

        st.divider()

        if st.button("⚙️  સેટિંગ્સ", key="nav_settings", width="stretch"):
            school_settings_dialog()
        if st.button("🚪  લૉગઆઉટ", key="nav_logout", width="stretch"):
            st.session_state.is_logged_in = False
            st.session_state.pop('teacher_data', None)
            st.session_state.pop('active_nav', None)
            st.toast("સફળતાપૂર્વક લૉગઆઉટ થયા", icon="👋")
            st.rerun()

        st.divider()
        st.html(
            f"""
            <div style="display:flex; align-items:center; gap:10px;">
                {avatar_html(teacher.get('name', 'શિક્ષક'), 34)}
                <div>
                    <div style="font-size:.85rem; font-weight:700; color:{TEXT};">{teacher.get('name', 'શિક્ષક')}</div>
                    <div style="font-size:.72rem; color:{TEXT_MUTED};">{teacher.get('username', '')}</div>
                </div>
            </div>
            """
        )


# ================= PAGE 1: DASHBOARD =================

def _class_daily_stats(class_id, all_sessions):
    """તાજેતરના સત્રના આંકડા અને પસંદ કરેલ વર્ગના અગાઉના સત્રો."""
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
    greeting_time = "સુપ્રભાત" if hour < 12 else ("શુભ બપોર" if hour < 17 else "શુભ સાંજ")

    standards, divisions, _ = _get_teacher_standards_and_divisions(teacher_id)

    col_head, col_ctrl = st.columns([1.5, 1.6], vertical_alignment="center")
    with col_head:
        st.html(
            f"""
            <div>
                <span style="font-size:.8rem;font-weight:600;color:{TEXT_MUTED};letter-spacing:.3px;">શિક્ષક પોર્ટલ</span>
                <h1 style="font-size:2rem;font-weight:800;color:{TEXT};margin:2px 0;">{greeting_time}, {teacher.get('name', 'શિક્ષક')} 👋</h1>
                <p style="font-size:.92rem;color:{TEXT_MUTED};margin:0;">આજે તમારા વર્ગખંડની હાજરી વિગતો અહીં જુઓ.</p>
            </div>
            """
        )
    with col_ctrl:
        c_std, c_div, c_ref = st.columns([1.4, 1.4, 0.8], vertical_alignment="center")
        with c_std:
            std_idx = standards.index(st.session_state.selected_standard) if st.session_state.selected_standard in standards else 0
            st.session_state.selected_standard = st.selectbox(
                "ધોરણ", options=standards, index=std_idx,
                label_visibility="collapsed", key="dash_std")
        with c_div:
            div_idx = divisions.index(st.session_state.selected_division) if st.session_state.selected_division in divisions else 0
            st.session_state.selected_division = st.selectbox(
                "વર્ગ / વિભાગ", options=divisions, index=div_idx,
                label_visibility="collapsed", key="dash_div")
        with c_ref:
            if st.button("🔄 રીફ્રેશ", key="dash_btn_ref", width="stretch"):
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
                    પસંદ કરેલ વર્ગ</div>
                <div style="font-size:1.3rem;font-weight:800;color:{TEXT};">
                    {st.session_state.selected_standard} — {st.session_state.selected_division}</div>
            </div>
            <div style="text-align:right;">
                <div style="font-size:.76rem;font-weight:600;color:{PRIMARY};">વિદ્યાર્થીઓ</div>
                <div style="font-size:1.7rem;font-weight:800;color:{TEXT};line-height:1;">{total_class_students}</div>
            </div>
        </div>
        """
    )
    st.write("")

    # KPI cards
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.html(stat_card("👥", "કુલ નોંધાયેલ", total_class_students, "આ વર્ગખંડમાં", "blue"))
    with k2:
        st.html(stat_card("✅", "આજે હાજર", present_today, f"{total_today} કુલમાંથી", "green"))
    with k3:
        st.html(stat_card("👤", "આજે ગેરહાજર", max(total_today - present_today, 0), "છેલ્લા તાસની હાજરી", "red"))
    with k4:
        st.html(stat_card("🎯", "હાજરી ટકાવારી", f"{rate_today}%", "આજના તાસની", "violet"))

    st.write("")

    # Face enrollment readiness alert
    problem_students = [s for s in enrolled_students if s.get('embedding_status') in ('legacy', 'missing', 'invalid')]
    if problem_students:
        legacy = [s for s in problem_students if s.get('embedding_status') == 'legacy']
        missing = [s for s in problem_students if s.get('embedding_status') != 'legacy']
        bits = []
        if legacy:
            bits.append(f"**{len(legacy)}** વિદ્યાર્થીઓનો જૂનો ફેસ ડેટા છે")
        if missing:
            bits.append(f"**{len(missing)}** વિદ્યાર્થીઓનો ફેસ ફોટો નથી")
        st.warning(
            "⚠️ ચહેરાની નોંધણી અધૂરી છે: " + " અને ".join(bits) +
            ". આ વિદ્યાર્થીઓની AI દ્વારા આપોઆપ હાજરી પુરાશે નહીં.",
            icon="🧠",
        )
        if st.button("સુધારવા માટે વિદ્યાર્થી પેજ ખોલો", key="dash_fix_faces", type="secondary"):
            st.session_state.active_nav = "students"
            st.rerun()

    # Attendance trend chart + quick actions
    col_chart, col_qa = st.columns([1.5, 1.0])
    with col_chart:
        st.html(f"<h3 style='margin:0 0 4px 0;'>હાજરી ટ્રેન્ડ — {st.session_state.selected_standard} {st.session_state.selected_division}</h3>")
        st.caption("પ્રત્યેક તાસ મુજબ ટકાવારી (છેલ્લા 12)")
        if class_sessions:
            recent = sorted(class_sessions, key=lambda s: s['timestamp_raw'])[-12:]
            trend_labels = _unique_chart_labels([f"{s['date_str']} {s['time_str']}" for s in recent])
            trend = pd.DataFrame({
                "હાજરી (%)": [round(s['present_count'] / s['total_count'] * 100, 1) if s['total_count'] else 0 for s in recent],
            }, index=trend_labels)
            st.bar_chart(trend, color=PRIMARY, height=280)
        else:
            empty_state("📈", "હજુ સુધી કોઈ હાજરી લેવાઈ નથી", "ટ્રેન્ડ જોવા માટે પ્રથમ હાજરી પૂરો.")

    with col_qa:
        st.html("<h3 style='margin:0 0 4px 0;'>ઝડપી ક્રિયાઓ</h3>")
        with st.container(border=True):
            st.html(
                f"""
                <div style="width:42px;height:42px;border-radius:12px;background:{PRIMARY_SOFT};color:{PRIMARY};
                            display:flex;align-items:center;justify-content:center;font-size:1.25rem;
                            margin-bottom:10px;">📸</div>
                <div style="font-size:1.05rem;font-weight:700;color:{TEXT};margin-bottom:6px;">AI સ્માર્ટ હાજરી</div>
                <div style="font-size:.86rem;color:{TEXT_MUTED};line-height:1.5;margin-bottom:16px;">
                    વર્ગખંડના 3–5 ફોટા અપલોડ કરો. AI સિસ્ટમ આપોઆપ હાજર વિદ્યાર્થીઓની ઓળખ કરશે; અનિશ્ચિત ચહેરા મેન્યુઅલ ચકાસણી માટે જશે.</div>
                """
            )
            if st.button("હાજરી પૂરો  →", type="primary", key="dash_btn_take_att", width="stretch"):
                st.session_state.active_nav = "attendance"
                st.rerun()
            st.write("")
            if st.button("➕  નવો વિદ્યાર્થી ઉમેરો", key="dash_btn_quick_add", width="stretch",
                         help="વિદ્યાર્થીની વિગત અને ફેસ ફોટા નોંધો"):
                st.session_state.active_nav = "students"
                st.session_state.show_add_student_dialog = True
                st.rerun()
            st.write("")
            if st.button("🕒  અહેવાલ જુઓ", key="dash_btn_quick_view", width="stretch"):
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
        page_header("વિદ્યાર્થીઓ", "વિદ્યાર્થીઓની નોંધણી કરો, રોલ નંબર અને ફેસ આઈડી મેનેજ કરો.")
    with col_t2:
        if st.button("➕ વિદ્યાર્થી ઉમેરો", type="primary", key="stu_btn_add_top", width="stretch"):
            add_student_dialog()

    st.write("")

    all_students = get_all_students_for_teacher(teacher_id)
    total_students = len(all_students)
    faces_ok = sum(1 for s in all_students if s.get('embedding_status') == 'ok')
    needs_attention = sum(1 for s in all_students if s.get('embedding_status') in ('legacy', 'missing', 'invalid'))
    unique_classes = len(set(s['class_badge'] for s in all_students))

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.html(stat_card("👥", "કુલ વિદ્યાર્થી", total_students, "બધા વર્ગોમાં", "blue"))
    with k2:
        st.html(stat_card("🧠", "ફેસ આઈડી તૈયાર", faces_ok, "AI ઓળખ સક્ષમ", "green"))
    with k3:
        st.html(stat_card("⚠️", "ધ્યાન આપવાની જરૂર", needs_attention, "ફોટો ઉમેરો/સુધારો", "amber"))
    with k4:
        st.html(stat_card("🎓", "કુલ વર્ગો", unique_classes, "વર્ગોની સંખ્યા", "violet"))

    st.write("")

    search_query = st.text_input(
        "વિદ્યાર્થી શોધો",
        placeholder="🔍  નામ, રોલ નંબર અથવા ધોરણ દ્વારા શોધો…",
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
            f"શું તમે ખરેખર **{pending['name']}** (રોલ નં {pending['roll_no']}) ને "
            f"**{pending['class_badge']}** માંથી દૂર કરવા માંગો છો? તેમની હાજરીનો રેકોર્ડ સચવાયેલો રહેશે.",
            icon="🗑️",
        )
        cdy1, cdy2, _ = st.columns([1, 1, 2])
        with cdy1:
            if st.button("હા, દૂર કરો", key="btn_confirm_del_yes", type="primary"):
                unenroll_student_from_class(pending['student_id'], pending['class_id'])
                st.session_state.confirm_delete = None
                st.toast(f"{pending['name']} ને વર્ગમાંથી દૂર કર્યા", icon="🗑️")
                st.rerun()
        with cdy2:
            if st.button("રદ કરો", key="btn_confirm_del_no"):
                st.session_state.confirm_delete = None
                st.rerun()
        st.write("")

    if not filtered_students:
        empty_state("👥", "કોઈ વિદ્યાર્થી મળ્યા નથી",
                    "નવા વિદ્યાર્થીને ફેસ આઈડી સાથે ઉમેરવા માટે ઉપર <b>➕ વિદ્યાર્થી ઉમેરો</b> પર ક્લિક કરો.")
        return

    table_header(
        ["વિદ્યાર્થી", "રોલ નંબર", "ધોરણ / વર્ગ", "વાલી મોબાઇલ (+91)", "ફેસ આઈડી સ્ટેટસ", "ક્રિયાઓ"],
        [2.1, 0.8, 0.9, 1.3, 1.2, 0.9],
    )

    for s in filtered_students:
        emb_status = s.get('embedding_status', 'missing')
        if emb_status == 'ok':
            status_pill = pill("નોંધાયેલ", "green")
        elif emb_status == 'legacy':
            status_pill = pill("ફરી નોંધણી જરૂરી", "red")
        elif emb_status == 'invalid':
            status_pill = pill("અમાન્ય ડેટા", "red")
        else:
            status_pill = pill("ફોટો નથી", "amber")

        sms_num = s.get('parent_mobile')
        sms_consent = s.get('sms_consent', True)
        if not sms_num:
            mob_pill = pill("નંબર નથી", "amber")
        elif not sms_consent:
            mob_pill = pill(f"{mask_mobile_number(sms_num)} (સંમતિ નથી)", "slate")
        else:
            mob_pill = pill(f"📩 {mask_mobile_number(sms_num)}", "blue")

        with st.container():
            col_s, col_r, col_c, col_mob, col_st, col_act = st.columns(
                [2.1, 0.8, 0.9, 1.3, 1.2, 0.9], vertical_alignment="center"
            )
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
            with col_mob:
                st.html(mob_pill)
            with col_st:
                st.html(status_pill)
            with col_act:
                ca1, ca2 = st.columns(2)
                with ca1:
                    if st.button("✏️", key=f"btn_edit_{s['student_id']}_{s['class_id']}", help="વિગત સુધારો"):
                        edit_student_dialog(s)
                with ca2:
                    if st.button("🗑️", key=f"btn_del_{s['student_id']}_{s['class_id']}", help="વર્ગમાંથી દૂર કરો"):
                        st.session_state.confirm_delete = s
                        st.rerun()
            row_divider()


# ================= STUDENT DIALOGS =================

def _pick_student_images(prefix, allow_camera=True):
    """વિદ્યાર્થી ફેસ ફોટા માટે અપલોડર અને કેમેરા. Returns (list_of_PIL_images, labels)."""
    images, labels = [], []
    mode = st.radio(
        "ફેસ ફોટા", ["ફોટો અપલોડ કરો", "કેમેરા વાપરો"] if allow_camera else ["ફોટો અપલોડ કરો"],
        horizontal=True, key=f"{prefix}_mode", label_visibility="collapsed",
    )
    if mode == "કેમેરા વાપરો":
        cam = st.camera_input("સ્પષ્ટ અને સામેથી દેખાતો ફોટો પાડો", key=f"{prefix}_cam")
        if cam:
            images = [cam]
            labels = ["કેમેરા ફોટો"]
    else:
        files = st.file_uploader(
            f"1–{MAX_PHOTOS} સ્પષ્ટ ફેસ ફોટા અપલોડ કરો (3+ ફોટા ભલામણ કરેલ છે)",
            type=['jpg', 'jpeg', 'png'],
            accept_multiple_files=True,
            key=f"{prefix}_files",
        )
        if files:
            images = files[:MAX_PHOTOS]
            labels = [f.name for f in images]
        if files and len(files) > MAX_PHOTOS:
            st.warning(f"માત્ર પ્રથમ {MAX_PHOTOS} ફોટા જ લેવામાં આવશે.", icon="⚠️")
    return images, labels


@st.dialog("➕ નવો વિદ્યાર્થી ઉમેરો")
def add_student_dialog():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')
    standards, divisions, _ = _get_teacher_standards_and_divisions(teacher_id)

    name = st.text_input("વિદ્યાર્થીનું પૂરું નામ *", placeholder="દા.ત. રજપૂત આયુષી", key="dlg_add_name")
    roll = st.text_input("રોલ નંબર *", placeholder="દા.ત. 1", key="dlg_add_roll")
    parent_mob = st.text_input(
        "વાલીનો મોબાઇલ નંબર (+91) *",
        placeholder="+919876543210 અથવા 10 અંકનો મોબાઇલ નંબર",
        key="dlg_add_mobile",
        help="વિદ્યાર્થી ગેરહાજર હોય ત્યારે વાલીને SMS સૂચના મોકલવા માટે ભારતીય મોબાઇલ નંબર ફરજિયાત છે.",
    )
    sms_consent = st.checkbox(
        "વાલીએ SMS દ્વારા ગેરહાજરી સૂચના મેળવવાની સંમતિ આપી છે (Parental SMS Consent)",
        value=True,
        key="dlg_add_sms_consent",
    )

    c1, c2 = st.columns(2)
    with c1:
        sel_std = st.selectbox("ધોરણ", options=standards, key="dlg_add_std")
    with c2:
        sel_div = st.selectbox("વર્ગ / વિભાગ", options=divisions, key="dlg_add_div")

    st.caption("💡 શ્રેષ્ઠ AI ઓળખ માટે અલગ-અલગ એંગલથી લીધેલા **3–5 ફોટા** અપલોડ કરો.")
    images, labels = _pick_student_images("dlg_add", allow_camera=True)

    if st.button("વિદ્યાર્થી નોંધણી કરો", type="primary", width="stretch", key="dlg_btn_save_stu"):
        if not name.strip():
            st.error("કૃપા કરીને વિદ્યાર્થીનું પૂરું નામ દાખલ કરો.")
            return
        if not roll.strip():
            st.error("કૃપા કરીને રોલ નંબર દાખલ કરો.")
            return

        mob_ok, norm_mob, mob_err = validate_and_normalize_indian_mobile(parent_mob)
        if not mob_ok:
            st.error(mob_err)
            return

        if not images:
            st.error("કૃપા કરીને ઓછામાં ઓછો એક ફેસ ફોટો આપો.")
            return

        try:
            pil_images = []
            for f in images:
                img = Image.open(f)
                pil_images.append(np.array(ImageOps.exif_transpose(img).convert('RGB')))

            with st.spinner("ફેસ ફીચર્સ (Embeddings) સ્કેન થઈ રહ્યા છે…"):
                embeddings, statuses = extract_enrollment_embeddings(pil_images)

            for st_ok in statuses:
                if not st_ok['ok']:
                    st.warning(f"ફોટો {st_ok['photo']}: {st_ok['reason']}", icon="⚠️")

            if not embeddings:
                st.error("કોઈ સ્પષ્ટ ચહેરો મળ્યો નથી. કૃપા કરીને સારો પ્રકાશ અને સામે દેખાતો ચહેરો હોય તેવો ફોટો લો.")
                return

            payload = build_embedding_payload(embeddings)
            class_id = _resolve_or_create_class_id(teacher_id, sel_std, sel_div)

            res, err = register_student_in_class(
                class_id,
                name.strip(),
                roll.strip(),
                payload,
                parent_mobile=norm_mob,
                sms_consent=sms_consent,
            )
            if err:
                st.error(err)
                return

            st.success(f"વિદ્યાર્થી '{name.strip()}' {len(embeddings)} ફેસ ફોટા અને મોબાઇલ નંબર ({mask_mobile_number(norm_mob)}) સાથે નોંધાયા!")
            time.sleep(0.9)
            st.rerun()
        except Exception as e:
            st.error(f"વિદ્યાર્થી નોંધણીમાં ભૂલ: {e}")


@st.dialog("✏️ વિદ્યાર્થી વિગત સુધારો")
def edit_student_dialog(student):
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    st.write(f"વિગત સુધારો: **{student['name']}** — રોલ નં {student['roll_no']}, {student['class_badge']}")

    new_name = st.text_input("વિદ્યાર્થીનું નામ *", value=student['name'], key="edit_name_in")
    new_roll = st.text_input("રોલ નંબર *", value=student['roll_no'], key="edit_roll_in")
    new_mob = st.text_input(
        "વાલીનો મોબાઇલ નંબર (+91) *",
        value=student.get('parent_mobile') or "",
        placeholder="+919876543210",
        key="edit_mobile_in",
    )
    new_consent = st.checkbox(
        "વાલીએ SMS દ્વારા ગેરહાજરી સૂચના મેળવવાની સંમતિ આપી છે (Parental SMS Consent)",
        value=bool(student.get('sms_consent', True)),
        key="edit_sms_consent",
    )

    emb_status = student.get('embedding_status', 'missing')
    if emb_status == 'legacy':
        st.warning("આ વિદ્યાર્થી પાસે જૂનો ફેસ ડેટા છે. AI ઓળખ સક્ષમ કરવા નીચે ફરી ફોટો અપલોડ કરો.", icon="🧠")
    elif emb_status == 'missing':
        st.warning("હજુ સુધી કોઈ ફેસ ફોટો નથી — AI ઓળખ આ વિદ્યાર્થીને છોડી દેશે.", icon="🧠")

    st.caption("નવા ફેસ ફોટા અપલોડ કરીને ફેસ ડેટા બદલી શકો છો (જૂનો ફેસ ડેટા બદલાઈ જશે).")
    images, _ = _pick_student_images("dlg_edit", allow_camera=False)

    if st.button("ફેરફારો સેવ કરો", type="primary", width="stretch", key="btn_save_edit_stu"):
        if not new_name.strip() or not new_roll.strip():
            st.error("નામ અને રોલ નંબર ખાલી ન હોઈ શકે.")
            return

        mob_ok, norm_mob, mob_err = validate_and_normalize_indian_mobile(new_mob)
        if not mob_ok:
            st.error(mob_err)
            return

        ok = update_student_details(
            student_id=student['student_id'],
            name=new_name.strip(),
            roll_no=new_roll.strip(),
            class_id=student['class_id'],
            parent_mobile=norm_mob,
            sms_consent=new_consent,
            teacher_id=teacher_id,
        )
        if not ok:
            st.error("વિદ્યાર્થી અપડેટ કરવામાં નિષ્ફળ અથવા તમને આ વર્ગ બદલવાની પરવાનગી નથી.")
            return

        if images:
            try:
                pil_images = []
                for f in images:
                    img = Image.open(f)
                    pil_images.append(np.array(ImageOps.exif_transpose(img).convert('RGB')))
                with st.spinner("ફેસ ફીચર્સ (Embeddings) સ્કેન થઈ રહ્યા છે…"):
                    embeddings, _ = extract_enrollment_embeddings(pil_images)
                if not embeddings:
                    st.error("નવા ફોટામાં કોઈ ચહેરો મળ્યો નથી — જૂનો ફેસ ડેટા યથાવત રાખેલ છે.")
                    return
                update_student_face_embeddings(student['student_id'], build_embedding_payload(embeddings))
                st.success(f"વિગત સાચવી લેવાઈ અને {len(embeddings)} ફેસ ફોટા સફળતાપૂર્વક અપડેટ થયા!")
            except Exception as e:
                st.error(f"વિગત સચવાઈ ગઈ પરંતુ ફેસ ડેટા અપડેટ ન થયો: {e}")
        else:
            st.success("વિદ્યાર્થી વિગત અને મોબાઇલ નંબર સફળતાપૂર્વક સુધારી!")
        time.sleep(0.7)
        st.rerun()


# ================= PAGE 3: TAKE ATTENDANCE =================

def _analysis_metrics(result):
    m1, m2, m3, m4, m5 = st.columns(5)
    with m1:
        st.html(stat_card("🖼️", "કુલ ફોટા", result['photos_processed'], "", "blue"))
    with m2:
        st.html(stat_card("🙂", "ઓળખાયેલા ચહેરા", result['faces_detected'], "", "violet"))
    with m3:
        st.html(stat_card("✅", "આપોઆપ હાજર", len(result['present']), "ખાતરીપૂર્વક મેળ", "green"))
    with m4:
        st.html(stat_card("🔍", "ચકાસણી જરૂરી", len(result['review']), "હાથથી પુષ્ટિ કરો", "amber"))
    with m5:
        st.html(stat_card("❓", "અજાણ્યા ચહેરા", len(result['unknown_faces']), "નોંધાયેલા નથી", "red"))


def _render_verification_queue(result):
    """અનિશ્ચિત મેળ: શિક્ષક ફોટો જોઈને હાજર કે ગેરહાજર નક્કી કરે છે."""
    decisions = st.session_state.att_decisions
    enrolled = st.session_state.get('att_enrolled_students', [])
    name_by_id = {s['student_id']: s['name'] for s in enrolled}
    roll_by_id = {s['student_id']: s['roll_no'] for s in enrolled}

    st.write("")
    st.html("<h3 style='margin:0 0 2px 0;'>🔍 મેન્યુઅલ ચકાસણી કતાર</h3>")
    st.caption(
        f"જે ચહેરાઓમાં સમાનતા {REVIEW_SIMILARITY} અને {CONFIDENT_SIMILARITY} વચ્ચે છે તે અહીં દર્શાવેલ છે. "
        "ચહેરો ઓળખીને જ હાજરીની પુષ્ટિ કરો — સચોટતા પ્રથમ."
    )

    for entry in result['review']:
        sid = entry['student_id']
        name = name_by_id.get(sid, f"વિદ્યાર્થી {sid}")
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
                    st.html(pill("ફોટો નથી", "slate"))
            with c_info:
                st.html(
                    f"<b>{name}</b> — રોલ નં {roll} &nbsp;&nbsp;"
                    + pill(f"મેળ {entry['similarity']:.3f}", "blue")
                    + " &nbsp;" + pill(f"ફોટો {entry['photo']}", "slate")
                )
                st.caption("AI દ્વારા સંભવિત મેળ — કૃપા કરીને ફોટો જોઈને પુષ્ટિ કરો.")
            with c_act:
                if decisions.get(sid):
                    st.html(pill("હાજર ચિહ્નિત", "green"))
                    if st.button("↩ રદ કરો", key=f"rev_undo_{sid}", width="stretch"):
                        decisions.pop(sid, None)
                        st.session_state.att_editor_version += 1
                        st.rerun()
                else:
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.button("✅ હાજર", key=f"rev_yes_{sid}", type="primary", width="stretch"):
                            decisions[sid] = True
                            st.session_state.att_editor_version += 1
                            st.rerun()
                    with b2:
                        if st.button("✖ ગેરહાજર", key=f"rev_no_{sid}", width="stretch"):
                            decisions[sid] = False
                            st.session_state.att_editor_version += 1
                            st.rerun()


def cv2_bgr_to_rgb(crop_bgr):
    import cv2
    return cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB) if crop_bgr is not None else None


def _render_unknown_faces(result):
    if not result['unknown_faces']:
        return
    with st.expander(f"❓ ઓળખાયા વગરના ચહેરા ({len(result['unknown_faces'])}) — નોંધાયેલા નથી અથવા અનિશ્ચિત"):
        st.caption("આ ચહેરાઓ વર્ગના કોઈ વિદ્યાર્થી સાથે મેળ ખાતા નથી.")
        cols = st.columns(6)
        for i, u in enumerate(result['unknown_faces']):
            with cols[i % 6]:
                crop = cv2_bgr_to_rgb(u.get('crop'))
                if crop is not None:
                    st.image(crop, width=96)
                    st.caption(f"ફોટો {u['photo']}")


def view_attendance():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    page_header(
        "હાજરી પૂરો",
        "વર્ગખંડના 3–5 ફોટા અપલોડ કરો — AI આપોઆપ હાજર વિદ્યાર્થીઓની ઓળખ કરશે; અનિશ્ચિત ચહેરા તમારી પુષ્ટિ માટે રહેશે.",
        badge="AI સ્માર્ટ ઓળખ",
    )
    st.write("")

    saved_msg = st.session_state.get('att_saved_banner')
    notif_summary = st.session_state.get('att_notif_summary')
    if saved_msg:
        c_msg, c_btn1, c_btn2 = st.columns([2.6, 1.0, 1.1], vertical_alignment="center")
        with c_msg:
            st.success(saved_msg, icon="✅")
        with c_btn1:
            if st.button("🕒 ઇતિહાસ જુઓ", key="att_go_history", type="primary", width="stretch"):
                st.session_state.att_saved_banner = None
                st.session_state.att_notif_summary = None
                st.session_state.active_nav = "history"
                st.rerun()
        with c_btn2:
            if st.button("📩 SMS સ્થિતિ", key="att_go_notifs", type="secondary", width="stretch"):
                st.session_state.att_saved_banner = None
                st.session_state.att_notif_summary = None
                st.session_state.active_nav = "notifications"
                st.rerun()

        if notif_summary is not None:
            if notif_summary['absent_count'] == 0:
                st.info("📩 બધા વિદ્યાર્થીઓ હાજર હોવાથી કોઈ વાલીને ગેરહાજરીનો SMS મોકલવામાં આવ્યો નથી.", icon="🎉")
            else:
                parts = []
                if notif_summary['sent']:
                    parts.append(f"**{notif_summary['sent']}** મોકલાયા")
                if notif_summary['duplicate_prevented']:
                    parts.append(f"**{notif_summary['duplicate_prevented']}** ડુપ્લિકેટ અટકાવ્યા")
                if notif_summary['skipped']:
                    parts.append(f"**{notif_summary['skipped']}** છોડ્યા (નંબર/સંમતિ/API બાકી)")
                if notif_summary['failed']:
                    parts.append(f"**{notif_summary['failed']}** નિષ્ફળ (SMS સૂચનાઓમાંથી ફરી પ્રયાસ કરો)")
                summary_text = f"📩 ગેરહાજર ({notif_summary['absent_count']}) વિદ્યાર્થીઓના વાલીઓને SMS જાણ: " + " · ".join(parts)
                if notif_summary['failed']:
                    st.warning(summary_text, icon="⚠️")
                else:
                    st.info(summary_text, icon="📩")

        st.session_state.att_saved_banner = None
        st.session_state.att_notif_summary = None
        st.write("")

    standards, divisions, _ = _get_teacher_standards_and_divisions(teacher_id)

    with st.container(border=True):
        st.markdown("##### 🎓 વર્ગખંડ વિગત")
        c_cd1, c_cd2 = st.columns(2)
        with c_cd1:
            std_idx = standards.index(st.session_state.selected_standard) if st.session_state.selected_standard in standards else 0
            chosen_std = st.selectbox("ધોરણ", options=standards, index=std_idx, key="att_std_sel")
            st.session_state.selected_standard = chosen_std
        with c_cd2:
            div_idx = divisions.index(st.session_state.selected_division) if st.session_state.selected_division in divisions else 0
            chosen_div = st.selectbox("વર્ગ / વિભાગ", options=divisions, index=div_idx, key="att_div_sel")
            st.session_state.selected_division = chosen_div

    class_id = _resolve_or_create_class_id(teacher_id, chosen_std, chosen_div)
    enrolled_students = get_class_enrolled_students(class_id) if class_id else []
    st.session_state.att_enrolled_students = enrolled_students
    candidates = [s for s in enrolled_students if s.get('embedding_status') == 'ok']

    chips = (
        f"**{len(enrolled_students)}** નોંધાયેલ · **{len(candidates)}** ફેસ-રેડી"
        + (f" · **{len(enrolled_students) - len(candidates)}** ફરી નોંધણી જરૂરી" if len(enrolled_students) > len(candidates) else "")
    )
    st.info(f"હાજરી વિસ્તાર: {chosen_std} — {chosen_div} · {chips}", icon="🎯")
    if not candidates and enrolled_students:
        st.error("આ વર્ગમાં કોઈ વિદ્યાર્થીનો ફેસ ડેટા ઉપલબ્ધ નથી. કૃપા કરીને પહેલા વિદ્યાર્થી પેજ પર જઈ ફોટો ઉમેરો.")
        return

    st.write("")

    # ---- Photo input card ----
    with st.container(border=True):
        st.markdown("##### 📷 વર્ગખંડના ફોટા")
        mode = st.radio("ઇનપુટ પદ્ધતિ", ["ફોટા અપલોડ કરો", "કેમેરાથી ફોટો પાડો"], horizontal=True, label_visibility="collapsed")

        images_source = []
        if mode == "ફોટા અપલોડ કરો":
            images_source = st.file_uploader(
                f"વધુમાં વધુ {MAX_PHOTOS} વર્ગખંડના ફોટા અપલોડ કરો ({RECOMMENDED_PHOTOS}+ ફોટા ભલામણ કરેલ છે)",
                type=['jpg', 'jpeg', 'png'],
                accept_multiple_files=True,
                key="att_file_upload",
            )
            if images_source and len(images_source) > MAX_PHOTOS:
                st.error(f"કૃપા કરીને એક સત્રમાં વધુમાં વધુ {MAX_PHOTOS} ફોટા અપલોડ કરો.")
                images_source = []
        else:
            cam = st.camera_input("📸 વર્ગખંડનો ફોટો પાડો", key="att_cam_upload")
            if cam:
                images_source = [cam]
                st.caption("કેમેરાથી એક સમયે એક ફોટો લેવાશે — 3–5 ફોટા અપલોડ કરવાથી સમગ્ર વર્ગનું સારું કવરેજ મળશે.")

        if images_source:
            thumbs = st.columns(min(len(images_source), 5))
            for i, f in enumerate(images_source):
                with thumbs[i % 5]:
                    st.image(f, width=130, caption=f"ફોટો {i + 1}")

        st.write("")
        run_analysis = st.button(
            "🤖 AI હાજરી શરૂ કરો", type="primary", key="btn_run_analysis", width="stretch",
            disabled=not images_source,
        )

    if run_analysis:
        if not images_source:
            st.error("કૃપા કરીને પહેલા વર્ગખંડનો ફોટો અપલોડ કરો અથવા પાડો.")
            return
        if not candidates:
            st.warning("આ વર્ગમાં કોઈ ફેસ-રેડી વિદ્યાર્થી નથી — પહેલા વિદ્યાર્થી ઉમેરો.", icon="⚠️")
            return
        if len(images_source) < RECOMMENDED_PHOTOS:
            st.warning(
                f"માત્ર {len(images_source)} ફોટો છે — {RECOMMENDED_PHOTOS}–{MAX_PHOTOS} ફોટા અપલોડ કરવાથી બીજી તરફ જોતા "
                "કે દૂર બેઠેલા બાળકોનું સારું કવરેજ મળે છે.", icon="⚠️")

        pil_images = []
        for f in images_source:
            img = Image.open(f)
            pil_images.append(np.array(ImageOps.exif_transpose(img).convert('RGB')))

        progress = st.progress(0.0, text="AI મોડેલ્સ તૈયાર થઈ રહ્યા છે…")

        def _progress_cb(i, total, _idx):
            frac = min((i + 1) / max(total, 1), 1.0)
            progress.progress(frac, text=f"ફોટો {i + 1} / {total} નું પૃથ્થકરણ થઈ રહ્યું છે…")

        with st.spinner("ચહેરા શોધવા અને ઓળખવાનું કાર્ય ચાલુ છે…"):
            result = run_session_analysis(pil_images, candidates, progress_cb=_progress_cb)

        result['class_id'] = class_id
        result['class_label'] = f"{chosen_std} — {chosen_div}"
        st.session_state.att_session = result
        st.session_state.att_decisions = {}
        st.session_state.att_editor_version += 1
        st.toast("હાજરી ઓળખ પૂર્ણ થઈ — નીચે પરિણામો ચકાસો.", icon="🤖")

    # ---- Results ----
    result = st.session_state.get('att_session')
    if not result:
        return

    st.write("")
    st.html("<h2 style='font-size:1.35rem;font-weight:700;color:%s;'>📋 સમીક્ષા કરો અને હાજરી કન્ફર્મ કરો</h2>" % TEXT)
    _analysis_metrics(result)

    if result['errors']:
        for err in result['errors'][:5]:
            st.caption(f"⚠️ {err}")

    st.write("")
    st.html("##### ✅ ખાતરીપૂર્વક ઓળખાયેલા — આપોઆપ હાજર")
    if result['present']:
        enrolled_now = st.session_state.get('att_enrolled_students', [])
        info_by_id = {s['student_id']: s for s in enrolled_now}
        rows = []
        for sid, m in result['present'].items():
            s = info_by_id.get(sid, {})
            rows.append({
                'રોલ નંબર': s.get('roll_no', '—'),
                'વિદ્યાર્થીનું નામ': s.get('name', f"વિદ્યાર્થી {sid}"),
                'મેળ ટકાવારી': f"{m['similarity']:.3f}",
                'ફોટો નંબર': m['photo'],
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.caption("કોઈ ખાતરીપૂર્વક મેળ મળ્યો નથી. નીચેની ચકાસણી કતાર જુઓ — સચોટતા પ્રથમ છે.")

    _render_verification_queue(result)
    _render_unknown_faces(result)

    if result.get('rejected'):
        reasons = {}
        for rj in result['rejected']:
            reasons[rj['reason']] = reasons.get(rj['reason'], 0) + 1
        with st.expander(f"🚫 ગુણવત્તા તપાસમાં બાદ કરેલા ચહેરા ({len(result['rejected'])})"):
            for reason, n in reasons.items():
                st.caption(f"• {reason}: {n}")

    st.write("")

    # ---- Final editable table ----
    st.html("##### 📝 અંતિમ હાજરી પત્રક")
    st.caption("સેવ કરતા પહેલા જરૂર જણાય તો ફેરફાર કરો. P = હાજર, A = ગેરહાજર.")

    enrolled_now = st.session_state.get('att_enrolled_students', [])
    decisions = st.session_state.att_decisions
    present_ids = set(result['present'].keys())

    rows = []
    for s in sorted(enrolled_now, key=_roll_sort_key):
        sid = s['student_id']
        if sid in present_ids:
            mark, status, source = "P", "AI દ્વારા ઓળખાયેલ", f"AI ફોટો {result['present'][sid]['photo']} (મેળ {result['present'][sid]['similarity']:.3f})"
        elif decisions.get(sid) is True:
            mark, status, source = "P", "શિક્ષક દ્વારા ચકાસાયેલ", "મેન્યુઅલ ચકાસણી"
        elif sid in [e['student_id'] for e in result['review']]:
            mark, status, source = "A", "અવગણેલ (ગેરહાજર)", f"અનિશ્ચિત (મેળ {max((e['similarity'] for e in result['review'] if e['student_id'] == sid), default=0):.3f})"
        else:
            mark, status, source = "A", "ગેરહાજર", "—"
        rows.append({
            "રોલ નંબર": s['roll_no'],
            "વિદ્યાર્થીનું નામ": s['name'],
            "હાજરી (P/A)": mark,
            "સ્થિતિ": status,
            "ઓળખ સ્ત્રોત": source,
            "વિદ્યાર્થી આઈડી": sid,
        })

    version = st.session_state.att_editor_version
    edited = st.data_editor(
        pd.DataFrame(rows),
        key=f"att_final_editor_{version}",
        hide_index=True,
        width="stretch",
        column_config={
            "રોલ નંબર": st.column_config.TextColumn("રોલ નંબર", disabled=True),
            "વિદ્યાર્થીનું નામ": st.column_config.TextColumn("વિદ્યાર્થીનું નામ", disabled=True),
            "હાજરી (P/A)": st.column_config.SelectboxColumn("હાજરી (P/A)", options=["P", "A"], required=True),
            "સ્થિતિ": st.column_config.TextColumn("સ્થિતિ", disabled=True),
            "ઓળખ સ્ત્રોત": st.column_config.TextColumn("ઓળખ સ્ત્રોત", disabled=True),
            "વિદ્યાર્થી આઈડી": st.column_config.NumberColumn("વિદ્યાર્થી આઈડી", disabled=True),
        },
    )
    st.session_state.att_final_df = edited

    st.write("")
    c_act1, c_act2, c_act3 = st.columns([1.1, 1.1, 0.9])
    clean_class_name = result.get('class_label', 'class').replace(" ", "_")
    time_str = datetime.now().strftime("%Y%m%d_%H%M")

    with c_act1:
        if st.button("💾 હાજરી સેવ કરો", type="primary", key="btn_confirm_att", width="stretch"):
            if edited is None or edited.empty:
                st.error("સેવ કરવા માટે કોઈ વિદ્યાર્થી મળ્યા નથી.")
                return
            try:
                now_dt = datetime.now()
                ts = now_dt.isoformat()
                session_id = f"{result['class_id']}_{ts[:16]}"
                att_date = now_dt.strftime("%Y-%m-%d")
                disp_date = now_dt.strftime("%d-%m-%Y")

                logs = [
                    {
                        'student_id': int(r['વિદ્યાર્થી આઈડી']),
                        'student_name': str(r['વિદ્યાર્થીનું નામ']),
                        'roll_no': str(r['રોલ નંબર']),
                        'class_id': result['class_id'],
                        'is_present': str(r['હાજરી (P/A)']).strip().upper() == 'P',
                        'timestamp': ts,
                    }
                    for _, r in edited.iterrows()
                ]
                create_attendance(logs)
                saved_present = sum(1 for l in logs if l['is_present'])
                msg = f"હાજરી સફળતાપૂર્વક સાચવી લીધી — કુલ {saved_present} હાજર / {len(logs)} વિદ્યાર્થીઓ."

                # Non-blocking automatic Fast2SMS notification for absent students only
                try:
                    notif_summary = notify_absent_students_for_session(
                        teacher_id=teacher_id,
                        class_id=result['class_id'],
                        class_name=result.get('class_label', 'વર્ગ'),
                        logs=logs,
                        enrolled_students=enrolled_now,
                        session_id=session_id,
                        attendance_date=att_date,
                        date_str=disp_date,
                    )
                except Exception as notif_err:
                    notif_summary = {
                        "absent_count": sum(1 for l in logs if not l['is_present']),
                        "sent": 0,
                        "failed": 0,
                        "skipped": 0,
                        "duplicate_prevented": 0,
                        "error": str(notif_err),
                    }

                st.session_state.att_saved_banner = msg
                st.session_state.att_notif_summary = notif_summary
                st.session_state.att_session = None
                st.session_state.att_decisions = {}
                st.session_state.att_final_df = None
                st.toast(msg, icon="✅")
                st.rerun()
            except Exception as e:
                st.error(f"હાજરી સાચવવામાં ભૂલ: {e}")

    with c_act2:
        export_df = edited.drop(columns=["વિદ્યાર્થી આઈડી"], errors="ignore")
        st.download_button(
            "📥 એક્સેલ ડાઉનલોડ (.xlsx)",
            data=generate_excel_bytes(export_df, sheet_name="હાજરી_પત્રક"),
            file_name=f"Attendance_{clean_class_name}_{time_str}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="btn_dl_excel",
            width="stretch",
        )

    with c_act3:
        if st.button("🗑️ સત્ર રદ કરો", key="btn_discard_att", width="stretch"):
            st.session_state.att_session = None
            st.session_state.att_decisions = {}
            st.session_state.att_final_df = None
            st.rerun()


def _roll_sort_key(s):
    try:
        return (0, int(s['roll_no']))
    except (ValueError, TypeError):
        return (1, str(s['roll_no']))


def _unique_chart_labels(labels):
    """Ensures bar_chart index labels remain unique if two sessions happen in the same minute."""
    seen = {}
    out = []
    for lbl in labels:
        cnt = seen.get(lbl, 0) + 1
        seen[lbl] = cnt
        out.append(lbl if cnt == 1 else f"{lbl} ({cnt})")
    return out


# ================= PAGE 4: REPORTS & HISTORY =================

def view_history():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    col_h1, col_h2 = st.columns([2.4, 1.0], vertical_alignment="center")
    with col_h1:
        page_header("અહેવાલ અને ઇતિહાસ", "દરેક તાસની હાજરી, ટકાવારી, ફિલ્ટર્સ અને એક્સેલ રિપોર્ટ સાથે.", badge="અહેવાલ")
    with col_h2:
        if st.button("🔄 રીફ્રેશ", key="hist_btn_ref", width="stretch"):
            st.rerun()

    st.write("")

    sessions = get_attendance_sessions_for_teacher(teacher_id)

    if not sessions:
        empty_state("📋", "હજુ સુધી કોઈ હાજરી લેવાઈ નથી",
                    "તમારી પ્રથમ હાજરી પૂરો — તેનો ઇતિહાસ અને રિપોર્ટ અહીં જોવા મળશે.")
        return

    # Filters
    class_names = sorted(set(s.get('class_name') or f"{s.get('standard')} — {s.get('division')}" for s in sessions))
    f1, f2, _ = st.columns([1.4, 1.4, 1.4])
    with f1:
        selected_class = st.selectbox("ધોરણ મુજબ ફિલ્ટર", options=["બધા વર્ગો"] + class_names, key="hist_class_filter")
    with f2:
        limit = st.selectbox("દર્શાવો", options=["બધા તાસ", "છેલ્લા 10", "છેલ્લા 25"], index=1, key="hist_limit")

    filtered = sessions
    if selected_class != "બધા વર્ગો":
        filtered = [s for s in sessions if (s.get('class_name') or f"{s.get('standard')} — {s.get('division')}") == selected_class]
    if limit != "બધા તાસ":
        n = int(limit.split()[-1])
        filtered = filtered[:n]

    # KPIs
    rates = [round(s['present_count'] / s['total_count'] * 100, 1) for s in filtered if s['total_count']]
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.html(stat_card("🗂️", "કુલ તાસ", len(filtered), "", "blue"))
    with k2:
        avg_rate = round(sum(rates) / len(rates), 1) if rates else 0
        st.html(stat_card("📊", "સરેરાશ હાજરી", f"{avg_rate}%", "", "violet"))
    with k3:
        best = max(rates) if rates else 0
        st.html(stat_card("🏆", "શ્રેષ્ઠ હાજરી", f"{best}%", "", "green"))
    with k4:
        total_logs = sum(s['total_count'] for s in filtered)
        st.html(stat_card("🧾", "કુલ નોંધણી", total_logs, "", "amber"))

    st.write("")
    st.html("##### 📈 પ્રત્યેક તાસ મુજબ હાજરી ટકાવારી")
    if filtered:
        sessions_with_data = [s for s in filtered if s['total_count']]
        if sessions_with_data:
            chart_labels = _unique_chart_labels([f"{s['date_str']} {s['time_str']}" for s in sessions_with_data])
            chart_data = pd.DataFrame({
                "હાજરી (%)": [round(s['present_count'] / s['total_count'] * 100, 1) for s in sessions_with_data],
            }, index=chart_labels)
            st.bar_chart(chart_data, color=PRIMARY, height=240)
        else:
            st.caption("કોઈ રેકોર્ડ મળ્યા નથી.")
    st.write("")

    # Sessions table
    sms_summary_map = get_session_sms_summary_map(teacher_id)
    table_header(["તારીખ", "ધોરણ / વર્ગ", "હાજર / કુલ", "SMS સ્થિતિ", "સમય", "ક્રિયાઓ"], [1.4, 1.4, 1.3, 1.2, 1.0, 1.9])
    for sess in filtered:
        rate = round(sess['present_count'] / sess['total_count'] * 100) if sess['total_count'] else 0
        rate_tone = "green" if rate >= 75 else ("amber" if rate >= 50 else "red")
        ns = sms_summary_map.get(sess['session_id'])
        absent_in_sess = max(sess['total_count'] - sess['present_count'], 0)
        if absent_in_sess == 0:
            sms_sess_pill = pill("બધા હાજર", "slate")
        elif not ns:
            sms_sess_pill = pill("SMS બાકી", "slate")
        elif ns['failed'] > 0:
            sms_sess_pill = pill(f"⚠️ {ns['sent']}/{ns['total']} મોકલ્યા", "red")
        elif ns['sent'] > 0:
            sms_sess_pill = pill(f"📩 {ns['sent']}/{ns['total']} મોકલ્યા", "green")
        else:
            sms_sess_pill = pill(f"⏭ {ns['skipped']} છોડ્યા", "amber")

        with st.container():
            c_d, c_c, c_v, c_w, c_t, c_act = st.columns([1.4, 1.4, 1.3, 1.2, 1.0, 1.9], vertical_alignment="center")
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
            with c_w:
                st.html(sms_sess_pill)
            with c_t:
                st.html(f"<span style='font-size:.9rem;color:{TEXT_MUTED};'>{sess['time_str']}</span>")
            with c_act:
                ca1, ca2, ca3 = st.columns(3)
                with ca1:
                    if st.button("👁 જુઓ", key=f"btn_view_{sess['session_id']}", help="હાજરી વિગત જુઓ"):
                        view_session_dialog(sess)
                with ca2:
                    sess_df = pd.DataFrame([
                        {
                            'રોલ નંબર': l['roll_no'],
                            'વિદ્યાર્થીનું નામ': l['student_name'],
                            'હાજરી': 'P' if l['is_present'] else 'A',
                            'સ્થિતિ': 'હાજર' if l['is_present'] else 'ગેરહાજર',
                            'તારીખ': sess['date_str'],
                            'સમય': sess['time_str'],
                        }
                        for l in sess['logs']
                    ])
                    safe_ts = str(sess['ts_key']).replace(':', '-')
                    st.download_button(
                        "📥 એક્સેલ",
                        data=generate_excel_bytes(sess_df, sheet_name="હાજરી_વિગત"),
                        file_name=f"Attendance_{sess['standard']}_{sess['division_letter']}_{safe_ts}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=f"dl_sess_{sess['session_id']}",
                    )
                with ca3:
                    if st.button("🗑 કાઢી નાખો", key=f"del_sess_{sess['session_id']}", help="આ હાજરી કાઢી નાખો"):
                        delete_attendance_session(sess['class_id'], sess['ts_key'])
                        st.toast("હાજરીનો રેકોર્ડ કાઢી નાખ્યો.", icon="🗑️")
                        st.rerun()
            row_divider()


@st.dialog("📋 હાજરી વિગત")
def view_session_dialog(session):
    teacher = st.session_state.get('teacher_data') or {}
    teacher_id = teacher.get('teacher_id')
    session_sms = {
        n['student_id']: n
        for n in get_sms_notifications_for_teacher(teacher_id)
        if n.get('attendance_session_id') == session.get('session_id')
    } if teacher_id else {}

    st.html(
        f"<h3 style='margin:0 0 4px 0;color:{TEXT};'>{session['standard']} — {session['division']}</h3>"
        f"<div style='font-size:.85rem;color:{TEXT_MUTED};margin-bottom:8px;'>{session['date_str']} · {session['time_str']}</div>"
    )
    st.html(
        pill(f"હાજર {session['present_count']}", "green") + "  " +
        pill(f"ગેરહાજર {session['total_count'] - session['present_count']}", "red") + "  " +
        pill(f"કુલ {session['total_count']}", "slate")
    )
    status_labels = {
        'sent': '✅ મોકલાયો',
        'failed': '❌ નિષ્ફળ',
        'skipped': '⏭️ છોડ્યો',
        'pending': '⏳ બાકી',
    }
    sorted_logs = sorted(session['logs'], key=_roll_sort_key)
    rows = []
    for l in sorted_logs:
        if l['is_present']:
            sms_cell = '—'
        else:
            n = session_sms.get(l['student_id'])
            sms_cell = status_labels.get(n.get('message_status'), 'બાકી') if n else 'બાકી'
        rows.append({
            'રોલ નંબર': l['roll_no'],
            'વિદ્યાર્થીનું નામ': l['student_name'],
            'હાજરી': 'P' if l['is_present'] else 'A',
            'સ્થિતિ': 'હાજર' if l['is_present'] else 'ગેરહાજર',
            'SMS સ્થિતિ': sms_cell,
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


# ================= PAGE 5: SMS NOTIFICATIONS =================

def view_notifications():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    col_n1, col_n2 = st.columns([2.4, 1.0], vertical_alignment="center")
    with col_n1:
        page_header(
            "SMS સૂચનાઓ",
            "ગેરહાજર વિદ્યાર્થીઓના વાલીઓને Fast2SMS દ્વારા મોકલેલા SMS સંદેશાઓની સ્થિતિ અને ઇતિહાસ.",
            badge="Fast2SMS DLT",
        )
    with col_n2:
        if st.button("🔄 રીફ્રેશ", key="notif_btn_ref", width="stretch"):
            st.rerun()

    st.write("")

    cfg = get_sms_config()
    ready, missing = is_sms_configured(cfg)
    if not ready:
        st.warning(
            f"⚠️ Fast2SMS API ક્રેડેન્શિયલ્સ હજુ સેટ કરેલ નથી ({', '.join(missing)}). "
            "એન્વાયર્નમેન્ટ વેરિએબલ્સ (`.env` અથવા સિસ્ટમ env vars) સેટ કર્યા પછી જ વાસ્તવિક SMS મોકલાશે.",
            icon="🔐",
        )

    all_notifs = get_sms_notifications_for_teacher(teacher_id)
    sent_cnt = sum(1 for n in all_notifs if n.get('message_status') == 'sent')
    failed_cnt = sum(1 for n in all_notifs if n.get('message_status') == 'failed')
    skipped_cnt = sum(1 for n in all_notifs if n.get('message_status') == 'skipped')
    attempted = sent_cnt + failed_cnt
    rate_pct = round((sent_cnt / attempted) * 100, 1) if attempted else 0.0

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.html(stat_card("✅", "મોકલાયેલ (Sent)", sent_cnt, "વાલીઓને SMS પહોંચ્યા", "green"))
    with k2:
        st.html(stat_card("❌", "નિષ્ફળ (Failed)", failed_cnt, "ફરી પ્રયાસ કરી શકાય", "red"))
    with k3:
        st.html(stat_card("⏭️", "છોડેલા (Skipped)", skipped_cnt, "નંબર/સંમતિ/API બાકી", "amber"))
    with k4:
        st.html(stat_card("🎯", "સફળતા દર", f"{rate_pct}%", f"{attempted} પ્રયાસોમાંથી", "blue"))

    st.write("")

    if not all_notifs:
        empty_state(
            "📩",
            "હજુ સુધી કોઈ SMS સૂચના નથી",
            "જ્યારે તમે હાજરી સેવ કરશો ત્યારે ગેરહાજર વિદ્યાર્થીઓના વાલીઓને મોકલેલા SMS અહીં દેખાશે.",
        )
        return

    status_options = {
        "બધી સ્થિતિ": "all",
        "મોકલાયેલ (Sent)": "sent",
        "નિષ્ફળ (Failed)": "failed",
        "છોડેલા (Skipped)": "skipped",
    }
    class_names = sorted({n.get('class_name') or 'વર્ગ' for n in all_notifs})

    f1, f2, _ = st.columns([1.4, 1.4, 1.4])
    with f1:
        sel_status_label = st.selectbox("સ્થિતિ મુજબ ફિલ્ટર", options=list(status_options.keys()), key="notif_status_filter")
    with f2:
        sel_class_name = st.selectbox("ધોરણ / વર્ગ", options=["બધા વર્ગો"] + class_names, key="notif_class_filter")

    sel_status = status_options[sel_status_label]
    filtered = all_notifs
    if sel_status != "all":
        filtered = [n for n in filtered if n.get('message_status') == sel_status]
    if sel_class_name != "બધા વર્ગો":
        filtered = [n for n in filtered if (n.get('class_name') or 'વર્ગ') == sel_class_name]

    if not filtered:
        empty_state("🔍", "પસંદ કરેલ ફિલ્ટર મુજબ કોઈ SMS નથી", "ફિલ્ટર બદલીને ફરી પ્રયાસ કરો.")
        return

    table_header(
        ["વિદ્યાર્થી અને વર્ગ", "વાલી મોબાઇલ", "તારીખ અને SMS વિગત", "સ્થિતિ", "ક્રિયા"],
        [1.8, 1.2, 2.3, 1.1, 0.9],
    )

    for n in filtered:
        st_val = n.get('message_status', 'pending')
        if st_val == 'sent':
            st_pill = pill("✅ મોકલાયો", "green")
        elif st_val == 'failed':
            st_pill = pill("❌ નિષ્ફળ", "red")
        elif st_val == 'skipped':
            st_pill = pill("⏭️ છોડ્યો", "amber")
        else:
            st_pill = pill("⏳ બાકી", "slate")

        masked_phone = mask_mobile_number(n.get('recipient_mobile'))
        req_id = n.get('provider_request_id')
        detail_note = n.get('error_message') or (f"Fast2SMS Request ID: {req_id}" if req_id else "")

        with st.container():
            c_stu, c_ph, c_msg, c_st, c_act = st.columns([1.8, 1.2, 2.3, 1.1, 0.9], vertical_alignment="center")
            with c_stu:
                st.html(
                    f"<div style='font-weight:700;color:{TEXT};font-size:.92rem;'>{n.get('student_name', 'વિદ્યાર્થી')}</div>"
                    f"<div style='font-size:.76rem;color:{TEXT_MUTED};'>{n.get('class_name', 'વર્ગ')} · {n.get('attendance_date', '')}</div>"
                )
            with c_ph:
                st.html(f"<span style='font-weight:600;color:{TEXT_BODY};font-size:.86rem;'>{masked_phone}</span>")
            with c_msg:
                st.html(
                    f"<div style='font-size:.82rem;color:{TEXT_BODY};'>{n.get('message_text') or n.get('attendance_date')}</div>"
                    + (f"<div style='font-size:.74rem;color:{TEXT_MUTED};margin-top:2px;'>{detail_note}</div>" if detail_note else "")
                )
            with c_st:
                st.html(st_pill)
            with c_act:
                if st_val in ('failed', 'skipped'):
                    if st.button("🔄 ફરી પ્રયાસ", key=f"retry_notif_{n['id']}", help="વાલીને SMS ફરી મોકલો"):
                        ok, rmsg = retry_sms_notification_entry(n['id'], teacher_id)
                        if ok:
                            st.toast(rmsg, icon="✅")
                        else:
                            st.toast(rmsg, icon="⚠️")
                        st.rerun()
                else:
                    st.html(f"<span style='font-size:.76rem;color:{TEXT_MUTED};'>પ્રયાસ: {int(n.get('retry_count') or 0) + 1}</span>")
            row_divider()


@st.dialog("⚙️ શાળા અને એકાઉન્ટ સેટિંગ્સ")
def school_settings_dialog():
    teacher = st.session_state.teacher_data
    teacher_id = teacher.get('teacher_id')

    st.markdown("##### શિક્ષક એકાઉન્ટ")
    st.text_input("શિક્ષકનું નામ", value=teacher.get('name', ''), disabled=True)
    st.text_input("વપરાશકર્તા નામ / ઈમેલ", value=teacher.get('username', ''), disabled=True)

    st.divider()
    st.markdown("##### નવો વર્ગ ઉમેરો")
    new_std = st.text_input("ધોરણ", placeholder="દા.ત. ધોરણ 5", key="cfg_new_std")
    new_div = st.text_input("વર્ગ / વિભાગ", placeholder="દા.ત. વર્ગ અ", key="cfg_new_div")
    if st.button("વર્ગ બનાવો", type="primary", width="stretch", key="cfg_btn_create_cls"):
        if not new_std.strip() or not new_div.strip():
            st.error("કૃપા કરીને ધોરણ અને વર્ગ બંને દાખલ કરો.")
            return
        cid = _resolve_or_create_class_id(teacher_id, new_std.strip(), new_div.strip())
        if cid:
            st.success(f"વર્ગ '{new_std.strip()} — {new_div.strip()}' સફળતાપૂર્વક બન્યો!")
            time.sleep(0.8)
            st.rerun()
        else:
            st.error("વર્ગ બનાવવામાં નિષ્ફળ.")

    st.divider()
    st.markdown("##### 📩 Fast2SMS & Indian DLT SMS API")
    sms_cfg = get_sms_config()
    sms_ready, sms_missing = is_sms_configured(sms_cfg)
    if sms_ready:
        st.success(
            f"Fast2SMS API સક્રિય છે · Route: **{sms_cfg['route']}** · Sender ID: **{sms_cfg['sender_id'] or 'Quick'}**",
            icon="✅",
        )
    else:
        st.warning(
            f"Fast2SMS API ગોઠવેલ નથી — ખૂટતા Env Vars: `{', '.join(sms_missing)}`",
            icon="⚠️",
        )
    st.caption(
        "સુરક્ષા માટે API Key અને DLT IDs માત્ર એન્વાયર્નમેન્ટ વેરિએબલ્સ (`FAST2SMS_API_KEY`, `FAST2SMS_SENDER_ID`, `FAST2SMS_DLT_MESSAGE_ID`) માં જ રાખો."
    )

    st.divider()
    st.markdown("##### AI ઓળખ સિસ્ટમ રૂપરેખા")
    st.caption(
        f"AI મોડેલ: InsightFace **buffalo_l** — SCRFD det_10g + ArcFace w600k_r50 (512D embeddings, cosine similarity)\n\n"
        f"• સ્વચાલિત હાજરી થ્રેશોલ્ડ: સમાનતા ≥ **{CONFIDENT_SIMILARITY}**\n\n"
        f"• મેન્યુઅલ ચકાસણી શ્રેણી: **{REVIEW_SIMILARITY}–{CONFIDENT_SIMILARITY}**\n\n"
        f"• {REVIEW_SIMILARITY} થી ઓછું: અજાણ્યા ચહેરા તરીકે ગણાશે\n\n"
        f"• ગુણવત્તા ફિલ્ટર: ડિટેક્શન સ્કોર ≥ 0.5, લઘુત્તમ ચહેરો 36 px, બ્લર અને લાઇટિંગ ચકાસણી"
    )


# ================= AUTH SCREEN =================

def register_teacher(username, name, password, confirm_password):
    if not username or not name or not password or not confirm_password:
        return False, "બધા ખાના ભરવા જરૂરી છે"
    if check_teacher_exists(username):
        return False, "આ વપરાશકર્તા નામ અથવા ઈમેલ પહેલેથી નોંધાયેલું છે"
    if password != confirm_password:
        return False, "પાસવર્ડ મેળ ખાતા નથી"
    try:
        res = create_teacher(username, name, password)
        if not res:
            return False, "ડેટાબેઝમાં શિક્ષકની નોંધણી થઈ શકી નથી."
        return True, "શિક્ષક સફળતાપૂર્વક નોંધાયા"
    except Exception as e:
        return False, f"અણધારી ભૂલ: {e}"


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

    db_status = get_database_status()

    col_l, col_center, col_r = st.columns([1, 1.3, 1])
    with col_center:
        # Database mode pill
        st.html(
            f"""
            <div style="text-align:center; margin-bottom:12px;">
                {pill("🟢 ક્લાઉડ સક્રિય (Supabase Cloud)", "green") if db_status == "cloud" else pill("🟡 સ્થાનિક ડેટાબેઝ સક્રિય (Offline Local Mode)", "amber")}
            </div>
            """
        )
        with st.container(border=True):
            if st.session_state.teacher_auth_mode == 'login':
                st.html(
                    f"""
                    <div style="margin-bottom:18px;">
                        <div style="font-size:1.5rem;font-weight:800;color:{TEXT};margin-bottom:4px;">સ્વાગત છે</div>
                        <div style="font-size:.92rem;color:{TEXT_MUTED};">શાળાના હાજરી પોર્ટલમાં લૉગઇન કરો.</div>
                    </div>
                    """
                )
                login_user = st.text_input("ઈમેલ અથવા વપરાશકર્તા નામ", placeholder="teacher@school.com", key="t_login_user")
                login_pass = st.text_input("પાસવર્ડ", type="password", placeholder="પાસવર્ડ દાખલ કરો", key="t_login_pass")
                st.write("")
                if st.button("લૉગઇન કરો", type="primary", width="stretch", key="t_btn_signin"):
                    if not login_user.strip() or not login_pass:
                        st.error("કૃપા કરીને વપરાશકર્તા નામ અને પાસવર્ડ બંને દાખલ કરો.")
                    elif login_teacher(login_user.strip(), login_pass):
                        st.toast("સફળતાપૂર્વક લૉગઇન થયા", icon="🎉")
                        time.sleep(0.5)
                        st.rerun()
                    else:
                        st.error("ખોટો વપરાશકર્તા નામ અથવા પાસવર્ડ.")
                st.write("")
                col_msg, col_act = st.columns([2, 1.4], vertical_alignment="center")
                with col_msg:
                    st.caption("એકાઉન્ટ નથી?")
                with col_act:
                    if st.button("નવું એકાઉન્ટ બનાવો", type="tertiary", width="stretch", key="t_btn_to_reg"):
                        st.session_state.teacher_auth_mode = 'register'
                        st.rerun()
            else:
                st.html(
                    f"""
                    <div style="margin-bottom:18px;">
                        <div style="font-size:1.5rem;font-weight:800;color:{TEXT};margin-bottom:4px;">નવું એકાઉન્ટ બનાવો</div>
                        <div style="font-size:.92rem;color:{TEXT_MUTED};">સ્માર્ટ હાજરી શરૂ કરવા માટે નોંધણી કરો.</div>
                    </div>
                    """
                )
                reg_name = st.text_input("શિક્ષકનું પૂરું નામ", placeholder="દા.ત. રમેશભાઈ પટેલ", key="t_reg_name")
                reg_user = st.text_input("ઈમેલ અથવા વપરાશકર્તા નામ", placeholder="teacher@school.com", key="t_reg_user")
                reg_pass = st.text_input("પાસવર્ડ", type="password", placeholder="પાસવર્ડ દાખલ કરો", key="t_reg_pass")
                reg_conf = st.text_input("પાસવર્ડની પુષ્ટિ કરો", type="password", placeholder="પાસવર્ડ ફરીથી દાખલ કરો", key="t_reg_conf")
                st.write("")
                if st.button("એકાઉન્ટ બનાવો", type="primary", width="stretch", key="t_btn_signup"):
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
                    st.caption("પહેલેથી જ એકાઉન્ટ છે?")
                with col_act:
                    if st.button("લૉગઇન કરો", type="tertiary", width="stretch", key="t_btn_to_login"):
                        st.session_state.teacher_auth_mode = 'login'
                        st.rerun()

    st.html(
        f"""
        <div style="text-align:center;font-size:.82rem;color:{TEXT_MUTED};margin-top:28px;margin-bottom:16px;">
            શ્રી ભીલવણ પ્રાથમિક શાળા &bull; સ્માર્ટ હાજરી પત્રક &bull; AI ડીપ-લર્નિંગ આધારિત ચહેરાની ઓળખ
        </div>
        """
    )


# Aliases
teacher_screen_login = teacher_auth_screen
teacher_screen_register = teacher_auth_screen
