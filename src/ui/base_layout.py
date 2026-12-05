"""
Lectra UI — design system and theme.

Theme modeled after modern SaaS dashboards (light slate palette, blue-600
primary, Inter typography, rounded-2xl cards, soft shadows). Provides the
global CSS plus small HTML helpers (cards, pills, avatars, page headers)
used by every screen.
"""

import streamlit as st

# ---------------- Design tokens ----------------
BG = "#F8FAFC"
CARD = "#FFFFFF"
BORDER = "#E2E8F0"
TEXT = "#0F172A"
TEXT_BODY = "#334155"
TEXT_MUTED = "#64748B"
TEXT_FAINT = "#94A3B8"
PRIMARY = "#155DFC"
PRIMARY_HOVER = "#1249D8"
PRIMARY_SOFT = "#EFF6FF"
PRIMARY_BORDER = "#BFDBFE"
SUCCESS = "#059669"
SUCCESS_SOFT = "#ECFDF5"
WARN = "#D97706"
WARN_SOFT = "#FEF3C7"
DANGER = "#DC2626"
DANGER_SOFT = "#FEF2F2"
VIOLET = "#6153F5"
VIOLET_SOFT = "#F0EEFF"


def _font_import():
    return (
        "@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap');"
    )


def _core_css():
    """CSS shared by all screens (auth + dashboard)."""
    return f"""
    {_font_import()}

    /* Hide Streamlit default chrome */
    #MainMenu, footer, header {{ visibility: hidden; height: 0; }}

    html, body, .stApp, button, input, label, p, span, h1, h2, h3, h4, h5 {{
        font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif !important;
    }}

    /* Streamlit's Material Symbols icons must keep their ligature font
       (raw icon names like "upload" would render as text otherwise) */
    span[data-testid="stIconMaterial"], span.stIconMaterial {{
        font-family: 'Material Symbols Rounded' !important;
        font-weight: normal !important;
        font-style: normal !important;
        letter-spacing: normal !important;
        text-transform: none !important;
        -webkit-font-feature-settings: 'liga' !important;
        font-feature-settings: 'liga' !important;
        -webkit-font-smoothing: antialiased !important;
    }}

    .stApp {{ background: {BG} !important; color: {TEXT_BODY}; }}

    h1, h2, h3, h4 {{
        color: {TEXT} !important;
        font-weight: 700 !important;
        letter-spacing: -0.3px !important;
    }}

    /* ---------- Buttons ---------- */
    button {{
        border-radius: 12px !important;
        font-weight: 600 !important;
        min-height: 44px !important;
        transition: all .18s cubic-bezier(.4,0,.2,1) !important;
    }}

    button[kind="primary"] {{
        background: {PRIMARY} !important;
        color: #FFFFFF !important;
        border: none !important;
        box-shadow: 0 3px 10px rgba(21, 93, 252, .30) !important;
    }}
    button[kind="primary"] p, button[kind="primary"] span {{ color: #FFFFFF !important; font-weight: 700 !important; }}
    button[kind="primary"]:hover {{
        background: {PRIMARY_HOVER} !important;
        transform: translateY(-1px);
        box-shadow: 0 6px 16px rgba(21, 93, 252, .38) !important;
    }}

    button[kind="secondary"], button[kind="tertiaryForm"] {{
        background: {CARD} !important;
        border: 1.5px solid {BORDER} !important;
        box-shadow: 0 1px 2px rgba(0,0,0,.04) !important;
    }}
    button[kind="secondary"] p, button[kind="secondary"] span,
    button[kind="tertiaryForm"] p, button[kind="tertiaryForm"] span {{ color: {TEXT} !important; }}
    button[kind="secondary"]:hover, button[kind="tertiaryForm"]:hover {{
        background: #F1F5F9 !important; border-color: {TEXT_FAINT} !important;
    }}

    button[kind="tertiary"] {{
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
    }}
    button[kind="tertiary"] p, button[kind="tertiary"] span {{ color: {PRIMARY} !important; font-weight: 700 !important; }}

    /* ---------- Sidebar ---------- */
    section[data-testid="stSidebar"] {{
        background: {CARD} !important;
        border-right: 1px solid {BORDER} !important;
    }}
    section[data-testid="stSidebar"] .block-container {{ padding: 1.1rem 0.9rem !important; }}
    div[data-testid="stSidebarHeader"],
    button[data-testid="stSidebarCollapseButton"] {{ display: none !important; }}

    section[data-testid="stSidebar"] button {{
        border-radius: 12px !important;
        min-height: 44px !important;
        padding: .55rem 1rem !important;
        justify-content: flex-start !important;
        text-align: left !important;
        margin-bottom: .35rem !important;
        border: 1.5px solid transparent !important;
        background: transparent !important;
        box-shadow: none !important;
    }}
    section[data-testid="stSidebar"] button > div {{
        justify-content: flex-start !important;
        width: 100% !important;
    }}
    section[data-testid="stSidebar"] button p, section[data-testid="stSidebar"] button span {{
        color: {TEXT_BODY} !important; font-weight: 600 !important;
    }}
    section[data-testid="stSidebar"] button:hover {{ background: #F1F5F9 !important; }}
    section[data-testid="stSidebar"] button[kind="primary"] {{
        background: {PRIMARY_SOFT} !important;
        border-color: {PRIMARY_BORDER} !important;
        box-shadow: none !important;
    }}
    section[data-testid="stSidebar"] button[kind="primary"] p,
    section[data-testid="stSidebar"] button[kind="primary"] span {{
        color: {PRIMARY} !important; font-weight: 700 !important;
    }}
    section[data-testid="stSidebar"] hr {{ border-color: {BORDER} !important; }}

    /* ---------- Inputs ---------- */
    div[data-baseweb="select"] > div {{
        border-radius: 10px !important; border-color: {BORDER} !important; background: {CARD} !important;
    }}
    div[data-baseweb="input"], div[data-baseweb="select"] {{
        max-width: 100% !important;
    }}
    input, textarea {{
        border-radius: 10px !important;
        border: 1.5px solid {BORDER} !important;
        background: {CARD} !important;
        color: {TEXT} !important;
        width: 100%;
        box-sizing: border-box;
    }}
    input:focus, textarea:focus {{
        border-color: {PRIMARY} !important;
        box-shadow: 0 0 0 3px rgba(21, 93, 252, .14) !important;
    }}
    div[data-baseweb="checkbox"] span {{ background: {CARD} !important; border-color: {BORDER} !important; }}

    /* ---------- Cards & containers ---------- */
    .attend-card {{
        background: {CARD};
        border: 1px solid {BORDER};
        border-radius: 18px;
        box-shadow: 0 1px 3px rgba(0,0,0,.04);
    }}
    div[data-testid="stVerticalBlockBorderWrapper"] {{
        background: {CARD} !important;
        border: 1px solid {BORDER} !important;
        border-radius: 18px !important;
        box-shadow: 0 1px 3px rgba(0,0,0,.04) !important;
    }}

    /* ---------- Alerts / toasts ---------- */
    div[data-testid="stAlert"] {{
        border-radius: 14px !important;
        border: 1px solid {BORDER} !important;
        background: {CARD} !important;
    }}

    /* ---------- Tables ---------- */
    div[data-testid="stDataFrame"] {{
        border: 1px solid {BORDER} !important;
        border-radius: 14px !important;
        overflow: hidden;
    }}

    /* ---------- Progress / spinner ---------- */
    div[data-testid="stProgress"] > div {{ background: {PRIMARY} !important; }}
    .stSpinner > div {{ border-top-color: {PRIMARY} !important; }}

    /* ---------- Dialogs ---------- */
    div[data-testid="stDialog"] div[role="dialog"] {{
        border-radius: 20px !important;
        border: 1px solid {BORDER} !important;
        box-shadow: 0 24px 60px rgba(2, 6, 23, .18) !important;
    }}

    /* ---------- Camera / uploader ---------- */
    div[data-testid="stCameraInput"] button,
    div[data-testid="stFileUploaderDropzone"] {{
        border-radius: 14px !important;
        border: 2px dashed {BORDER} !important;
        background: #F8FAFC !important;
    }}
    div[data-testid="stFileUploaderDropzone"] button,
    div[data-testid="stCameraInput"] button {{
        min-height: 36px !important;
        padding: 2px 14px !important;
        font-size: .85rem !important;
        border-radius: 9px !important;
        background: {CARD} !important;
        border: 1px solid {BORDER} !important;
        box-shadow: none !important;
        display: inline-flex !important;
        white-space: nowrap !important;
    }}

    /* ---------- Misc ---------- */
    hr {{ border-color: {BORDER} !important; opacity: .6; }}
    img {{ border-radius: 10px; }}
    """


def style_background_layout():
    st.html(f"""<style>.stApp {{ background: {BG} !important; }}</style>""")


def style_background_home():
    st.html(f"""<style>.stApp {{ background: {BG} !important; }}</style>""")


def style_background_dashboard():
    st.html(f"""<style>.stApp {{ background: {BG} !important; }}</style>""")


def style_dashboard_layout():
    """Main app shell: dashboard + all pages."""
    st.html(
        f"""<style>
        {_core_css()}

        .block-container {{
            max-width: 1360px !important;
            padding: 1.6rem 2.2rem 3rem 2.2rem !important;
        }}

        /* Compact horizontal action buttons inside table rows */
        div[data-testid="stHorizontalBlock"] button[key*="btn_view_"],
        div[data-testid="stHorizontalBlock"] button[key*="dl_sess_"],
        div[data-testid="stHorizontalBlock"] button[key*="del_sess_"],
        div[data-testid="stHorizontalBlock"] button[key*="btn_edit_"],
        div[data-testid="stHorizontalBlock"] button[key*="btn_del_"],
        div[data-testid="stHorizontalBlock"] button[key*="retry_notif_"] {{
            min-height: 34px !important;
            padding: 2px 12px !important;
            font-size: .82rem !important;
            border-radius: 9px !important;
        }}
        div[data-testid="stHorizontalBlock"] button[key*="btn_view_"],
        div[data-testid="stHorizontalBlock"] button[key*="btn_edit_"],
        div[data-testid="stHorizontalBlock"] button[key*="retry_notif_"] {{
            background: {PRIMARY_SOFT} !important; border: 1px solid {PRIMARY_BORDER} !important;
        }}
        div[data-testid="stHorizontalBlock"] button[key*="btn_view_"] p,
        div[data-testid="stHorizontalBlock"] button[key*="btn_edit_"] p,
        div[data-testid="stHorizontalBlock"] button[key*="retry_notif_"] p {{ color: {PRIMARY} !important; }}
        div[data-testid="stHorizontalBlock"] button[key*="dl_sess_"] {{
            background: {SUCCESS_SOFT} !important; border: 1px solid #A7F3D0 !important;
        }}
        div[data-testid="stHorizontalBlock"] button[key*="dl_sess_"] p {{ color: {SUCCESS} !important; }}
        div[data-testid="stHorizontalBlock"] button[key*="del_sess_"],
        div[data-testid="stHorizontalBlock"] button[key*="btn_del_"] {{
            background: {DANGER_SOFT} !important; border: 1px solid #FECACA !important;
        }}
        div[data-testid="stHorizontalBlock"] button[key*="del_sess_"] p,
        div[data-testid="stHorizontalBlock"] button[key*="btn_del_"] p {{ color: {DANGER} !important; }}

        /* Responsive: tighten layout on small screens */
        @media (max-width: 900px) {{
            .block-container {{ padding: 1rem .9rem 2rem .9rem !important; }}
            .attend-card {{ border-radius: 14px; }}
        }}
        </style>"""
    )


def style_base_layout():
    """Auth screen: centered, calm, focused."""
    st.html(
        f"""<style>
        {_core_css()}

        .block-container {{
            max-width: 940px !important;
            margin: auto;
            padding-top: 2.4rem !important;
        }}

        button[kind="primary"] {{ min-height: 48px !important; }}
        @media (max-width: 640px) {{
            .block-container {{ padding: 1rem .9rem 2rem .9rem !important; }}
        }}
        </style>"""
    )


# ==================== HTML HELPERS ====================

def page_header(title, subtitle="", badge=""):
    """Consistent page title block used on every screen."""
    badge_html = (
        f'<span style="font-size:.72rem;font-weight:700;color:{PRIMARY};'
        f'background:{PRIMARY_SOFT};border:1px solid {PRIMARY_BORDER};'
        f'border-radius:9999px;padding:3px 10px;letter-spacing:.5px;'
        f'text-transform:uppercase;margin-bottom:8px;display:inline-block;">{badge}</span>'
        if badge else ""
    )
    st.html(
        f"""
        <div style="margin: 4px 0 6px 0;">
            {badge_html}
            <h1 style="font-size: clamp(1.55rem, 3vw, 2.05rem); font-weight: 800; color: {TEXT};
                       margin: 0; text-align: left; line-height: 1.15;">{title}</h1>
            <p style="font-size: .92rem; color: {TEXT_MUTED}; margin: 6px 0 0 0;">{subtitle}</p>
        </div>
        """
    )


def stat_card(icon, label, value, sub="", tone="blue"):
    """KPI metric card (used across dashboard / students / reports)."""
    tones = {
        "blue": (PRIMARY_SOFT, PRIMARY),
        "green": (SUCCESS_SOFT, SUCCESS),
        "red": (DANGER_SOFT, DANGER),
        "violet": (VIOLET_SOFT, VIOLET),
        "amber": (WARN_SOFT, WARN),
    }
    bg, fg = tones.get(tone, tones["blue"])
    sub_html = f'<div style="font-size:.8rem;color:{TEXT_MUTED};margin-top:2px;">{sub}</div>' if sub else ""
    return f"""
    <div class="attend-card" style="padding:20px 22px;height:100%;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <div style="width:40px;height:40px;border-radius:12px;background:{bg};color:{fg};
                        display:flex;align-items:center;justify-content:center;font-size:1.2rem;">{icon}</div>
            <span style="font-size:.72rem;color:{TEXT_FAINT};font-weight:600;
                         text-transform:uppercase;letter-spacing:.5px;">{label}</span>
        </div>
        <div style="font-size:2.05rem;font-weight:800;color:{TEXT};line-height:1.1;">{value}</div>
        <div style="font-size:.92rem;font-weight:600;color:{TEXT_BODY};margin-top:4px;">{label.split('·')[0].strip()}</div>
        {sub_html}
    </div>
    """


def pill(text, tone="blue"):
    tones = {
        "blue": (PRIMARY_SOFT, PRIMARY),
        "green": (SUCCESS_SOFT, SUCCESS),
        "red": (DANGER_SOFT, DANGER),
        "amber": (WARN_SOFT, WARN),
        "violet": (VIOLET_SOFT, VIOLET),
        "slate": ("#F1F5F9", TEXT_BODY),
    }
    bg, fg = tones.get(tone, tones["blue"])
    return (
        f'<span style="background:{bg};color:{fg};border-radius:9999px;'
        f'padding:4px 12px;font-weight:600;font-size:.78rem;display:inline-block;">{text}</span>'
    )


def avatar_html(name, size=38):
    clean = str(name).strip()
    initials = "".join([p[0].upper() for p in clean.split()[:2]]) or "ST"
    palette = [
        (PRIMARY_SOFT, PRIMARY),
        (SUCCESS_SOFT, SUCCESS),
        (VIOLET_SOFT, VIOLET),
        (WARN_SOFT, WARN),
        ("#FDF2F8", "#DB2777"),
    ]
    bg, fg = palette[abs(hash(clean)) % len(palette)]
    return (
        f'<div style="width:{size}px;height:{size}px;border-radius:50%;background:{bg};'
        f'color:{fg};font-weight:700;font-size:{size*0.36:.0f}px;display:flex;'
        f'align-items:center;justify-content:center;border:1.5px solid {fg}30;flex-shrink:0;">'
        f'{initials}</div>'
    )


def info_banner(html):
    st.html(f'<div class="attend-card" style="padding:16px 20px;">{html}</div>')


def empty_state(icon, title, subtitle):
    st.html(
        f"""
        <div class="attend-card" style="padding:44px 20px;text-align:center;">
            <div style="font-size:2rem;margin-bottom:8px;">{icon}</div>
            <div style="font-size:1.08rem;font-weight:700;color:{TEXT};">{title}</div>
            <div style="font-size:.88rem;color:{TEXT_MUTED};margin-top:4px;">{subtitle}</div>
        </div>
        """
    )


def table_header(columns, flexes):
    """Styled table header row (flex-based, matches custom row markup)."""
    cells = "".join(
        f'<div style="flex:{f};{"text-align:right" if i == len(columns) - 1 else ""};">{c}</div>'
        for i, (c, f) in enumerate(zip(columns, flexes))
    )
    st.html(
        f"""
        <div class="attend-card" style="padding:10px 20px;">
            <div style="display:flex;align-items:center;padding:10px 0;border-bottom:1px solid #F1F5F9;
                        font-size:.78rem;font-weight:700;color:{TEXT_MUTED};text-transform:uppercase;
                        letter-spacing:.5px;">{cells}</div>
        </div>
        """
    )


def row_divider():
    st.html("<hr style='margin:0;border:none;border-top:1px solid #F1F5F9;' />")
