import streamlit as st

def style_background_layout():
    st.markdown(
        """<style>
.stApp {
    background: #F8FAFC !important;
}
</style>""",
        unsafe_allow_html=True
    )

def style_background_home():
    st.markdown(
        """
        <style>

        .stApp {
            background: linear-gradient(180deg, #F0F4FF 0%, #F8FAFC 100%) !important;
            background-attachment: fixed !important;
        }

        .stApp div[data-testid="stColumn"] {
            background-color: #FFFFFF !important;
            padding: 2.2rem 2rem !important;
            border-radius: 2rem !important;
            border: 1px solid #E2E8F0 !important;
            box-shadow: 0 10px 25px -5px rgba(0, 128, 255, 0.08), 0 8px 10px -6px rgba(124, 58, 237, 0.06) !important;
            max-width: 800px;
            margin: auto;
            transition: all 0.25s ease-in-out !important;
        }

        .stApp div[data-testid="stColumn"]:hover {
            transform: translateY(-3px) !important;
            box-shadow: 0 18px 30px -10px rgba(124, 58, 237, 0.14), 0 8px 15px -5px rgba(0, 128, 255, 0.1) !important;
            border-color: #CBD5E1 !important;
        }

        </style>
        """,
        unsafe_allow_html=True
    )


def style_background_dashboard():
    st.markdown(
        """
        <style>
            .stApp {
                background: #F8FAFC !important;
            }
        </style>
        """,
        unsafe_allow_html=True
    )


def style_dashboard_layout():
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=Outfit:wght@400;500;600;700;800&display=swap');

        /* Hide Streamlit default chrome */
        #MainMenu, footer, header {
            visibility: hidden;
            height: 0;
        }

        .stApp {
            background-color: #F8FAFC !important;
            font-family: 'Plus Jakarta Sans', 'Outfit', sans-serif !important;
        }

        /* Wide Container for SaaS Dashboard */
        .block-container {
            max-width: 1380px !important;
            padding-top: 1.5rem !important;
            padding-bottom: 3rem !important;
            padding-left: 2.2rem !important;
            padding-right: 2.2rem !important;
        }

        /* Modern Sidebar */
        section[data-testid="stSidebar"] {
            background-color: #FFFFFF !important;
            border-right: 1px solid #E2E8F0 !important;
            box-shadow: 2px 0 8px rgba(0, 0, 0, 0.02) !important;
            width: 255px !important;
        }

        section[data-testid="stSidebar"] .block-container {
            padding: 1.2rem 1rem !important;
        }

        /* Hide raw sidebar collapse text leak */
        button[data-testid="stSidebarCollapseButton"] {
            display: none !important;
        }

        /* Base button typography */
        button {
            font-family: 'Plus Jakarta Sans', 'Outfit', sans-serif !important;
            letter-spacing: 0.2px !important;
            transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
        }

        /* PRIMARY BLUE BUTTONS - CRISP WHITE TEXT ALWAYS */
        button[data-testid="baseButton-primary"],
        button[kind="primary"] {
            background: #2563EB !important;
            color: #FFFFFF !important;
            border: none !important;
            border-radius: 12px !important;
            font-weight: 700 !important;
            box-shadow: 0 4px 12px rgba(37, 99, 235, 0.28) !important;
            min-height: 46px !important;
        }

        button[data-testid="baseButton-primary"] *,
        button[kind="primary"] *,
        button[data-testid="baseButton-primary"] p,
        button[data-testid="baseButton-primary"] span,
        button[kind="primary"] p,
        button[kind="primary"] span {
            color: #FFFFFF !important;
            font-weight: 700 !important;
            font-size: 0.95rem !important;
        }

        button[data-testid="baseButton-primary"]:hover,
        button[kind="primary"]:hover {
            background: #1D4ED8 !important;
            box-shadow: 0 6px 16px rgba(37, 99, 235, 0.38) !important;
            transform: translateY(-1px) !important;
        }

        /* SECONDARY BUTTONS - CRISP WHITE WITH DARK HIGH-CONTRAST TEXT */
        button[data-testid="baseButton-secondary"],
        button[kind="secondary"] {
            background: #FFFFFF !important;
            border: 1.5px solid #CBD5E1 !important;
            border-radius: 12px !important;
            font-weight: 600 !important;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04) !important;
            min-height: 46px !important;
        }

        button[data-testid="baseButton-secondary"] *,
        button[kind="secondary"] *,
        button[data-testid="baseButton-secondary"] p,
        button[data-testid="baseButton-secondary"] span,
        button[kind="secondary"] p,
        button[kind="secondary"] span {
            color: #0F172A !important;
            font-weight: 600 !important;
            font-size: 0.95rem !important;
        }

        button[data-testid="baseButton-secondary"]:hover,
        button[kind="secondary"]:hover {
            background: #F1F5F9 !important;
            border-color: #94A3B8 !important;
            transform: translateY(-1px) !important;
        }

        button[data-testid="baseButton-secondary"]:hover *,
        button[kind="secondary"]:hover * {
            color: #000000 !important;
        }

        /* TERTIARY BUTTONS */
        button[data-testid="baseButton-tertiary"],
        button[kind="tertiary"] {
            background: #F8FAFC !important;
            border: 1.5px solid #E2E8F0 !important;
            border-radius: 10px !important;
        }

        button[data-testid="baseButton-tertiary"] *,
        button[kind="tertiary"] * {
            color: #2563EB !important;
            font-weight: 700 !important;
        }

        /* SIDEBAR SPECIFIC BUTTON STYLING */
        section[data-testid="stSidebar"] button {
            border-radius: 12px !important;
            min-height: 44px !important;
            padding: 0.65rem 1rem !important;
            text-align: left !important;
            justify-content: flex-start !important;
            margin-bottom: 0.4rem !important;
        }

        /* Sidebar Active Tab: Soft sky-blue pill with vibrant blue text */
        section[data-testid="stSidebar"] button[data-testid="baseButton-primary"],
        section[data-testid="stSidebar"] button[kind="primary"] {
            background: #EFF6FF !important;
            border: 1.5px solid #BFDBFE !important;
            box-shadow: 0 1px 3px rgba(37, 99, 235, 0.1) !important;
        }

        section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] *,
        section[data-testid="stSidebar"] button[kind="primary"] *,
        section[data-testid="stSidebar"] button[data-testid="baseButton-primary"] p,
        section[data-testid="stSidebar"] button[kind="primary"] p {
            color: #1D4ED8 !important;
            font-weight: 700 !important;
        }

        /* Sidebar Inactive Tab: Clean white button with bold dark slate text */
        section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"],
        section[data-testid="stSidebar"] button[kind="secondary"] {
            background: #FFFFFF !important;
            border: 1px solid #E2E8F0 !important;
            box-shadow: none !important;
        }

        section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"] *,
        section[data-testid="stSidebar"] button[kind="secondary"] *,
        section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"] p,
        section[data-testid="stSidebar"] button[kind="secondary"] p {
            color: #334155 !important;
            font-weight: 600 !important;
        }

        section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"]:hover {
            background: #F1F5F9 !important;
            border-color: #CBD5E1 !important;
        }

        section[data-testid="stSidebar"] button[data-testid="baseButton-secondary"]:hover * {
            color: #0F172A !important;
        }

        /* Headings & Text */
        h1, h2, h3, h4 {
            font-family: 'Plus Jakarta Sans', 'Outfit', sans-serif !important;
            color: #0F172A !important;
            font-weight: 700 !important;
            letter-spacing: -0.3px !important;
        }

        p, span, label {
            font-family: 'Plus Jakarta Sans', 'Outfit', sans-serif !important;
            color: #334155;
        }

        /* Clean SaaS Cards */
        .attend-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 16px;
            padding: 24px;
            box-shadow: 0 1px 3px 0 rgba(0, 0, 0, 0.03);
            margin-bottom: 20px;
        }

        /* Inputs & Dropdowns */
        div[data-baseweb="select"] > div {
            border-radius: 10px !important;
            border-color: #CBD5E1 !important;
            background-color: #FFFFFF !important;
            font-size: 0.92rem !important;
        }

        input {
            border-radius: 10px !important;
            border: 1.5px solid #CBD5E1 !important;
            background-color: #FFFFFF !important;
            font-size: 0.92rem !important;
            padding: 0.6rem 0.85rem !important;
        }

        input:focus {
            border-color: #2563EB !important;
            box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.15) !important;
        }

        /* Table Custom Styling */
        div[data-testid="stDataFrame"] {
            border-radius: 12px;
            overflow: hidden;
            border: 1px solid #E2E8F0;
        }

        /* Native Streamlit Border Container as Clean White Card */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #FFFFFF !important;
            border: 1px solid #E2E8F0 !important;
            border-radius: 20px !important;
            box-shadow: 0 10px 30px -5px rgba(0, 128, 255, 0.06), 0 4px 12px -3px rgba(124, 58, 237, 0.05) !important;
            padding: 26px 24px !important;
        }

        /* Badge Utilities */
        .pill-badge {
            display: inline-flex;
            align-items: center;
            padding: 4px 12px;
            border-radius: 9999px;
            font-size: 0.82rem;
            font-weight: 600;
        }
        .pill-success {
            background-color: #ECFDF5;
            color: #059669;
        }
        .pill-danger {
            background-color: #FEF2F2;
            color: #DC2626;
        }
        .pill-blue {
            background-color: #EFF6FF;
            color: #2563EB;
        }
        .pill-purple {
            background-color: #F5F3FF;
            color: #7C3AED;
        }

        /* History Table Pill Buttons */
        div[data-testid="stHorizontalBlock"] button[key*="btn_view_"],
        div[data-testid="stHorizontalBlock"] button[key*="btn_view_"] p {
            background: #EFF6FF !important;
            color: #2563EB !important;
            border: 1px solid #BFDBFE !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            font-size: 0.82rem !important;
            min-height: 34px !important;
            padding: 2px 10px !important;
        }

        div[data-testid="stHorizontalBlock"] button[key*="dl_sess_"],
        div[data-testid="stHorizontalBlock"] button[key*="dl_sess_"] p {
            background: #ECFDF5 !important;
            color: #059669 !important;
            border: 1px solid #A7F3D0 !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            font-size: 0.82rem !important;
            min-height: 34px !important;
            padding: 2px 10px !important;
        }

        div[data-testid="stHorizontalBlock"] button[key*="del_sess_"],
        div[data-testid="stHorizontalBlock"] button[key*="del_sess_"] p {
            background: #FEF2F2 !important;
            color: #DC2626 !important;
            border: 1px solid #FECACA !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            font-size: 0.82rem !important;
            min-height: 34px !important;
            padding: 2px 10px !important;
        }

        /* Interactive Action Row */
        .qa-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 12px 14px;
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            margin-bottom: 10px;
            transition: all 0.18s ease;
            cursor: pointer;
        }
        .qa-row:hover {
            border-color: #CBD5E1;
            background: #F8FAFC;
            transform: translateX(2px);
        }

        </style>
        """,
        unsafe_allow_html=True
    )


def style_base_layout():
    st.markdown(
        """
        <style>

        @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700;800;900&family=Poppins:wght@300;400;500;600;700;800&display=swap');

        /* Hide Streamlit default top bar */
        #MainMenu, footer, header {
            visibility: hidden;
        }

        /* Center content and limit width */
        .block-container {
            max-width: 920px;
            margin: auto;
            padding-top: 2rem !important;
        }

        /* Typography */
        h1 {
            font-family: 'Outfit', sans-serif !important;
            font-size: 2.5rem !important;
            font-weight: 800 !important;
            line-height: 1.15 !important;
            margin-bottom: 0.5rem !important;
            text-align: center;
            color: #0F172A !important;
        }

        h2 {
            font-family: 'Outfit', sans-serif !important;
            font-size: 1.75rem !important;
            font-weight: 700 !important;
            line-height: 1.2 !important;
            color: #1E293B !important;
            margin-bottom: 0.5rem !important;
        }

        h3, h4 {
            font-family: 'Outfit', sans-serif !important;
            color: #1E293B !important;
            font-weight: 600 !important;
        }

        p, label {
            font-family: 'Outfit', sans-serif !important;
            color: #334155;
        }

        /* Clean modern inputs */
        input {
            border-radius: 0.75rem !important;
            border: 1.5px solid #CBD5E1 !important;
            padding: 0.65rem 0.9rem !important;
            font-size: 0.95rem !important;
            background-color: #FFFFFF !important;
            color: #0F172A !important;
        }

        input:focus {
            border-color: #7C3AED !important;
            box-shadow: 0 0 0 3px rgba(124, 58, 237, 0.15) !important;
        }

        /* Make inputs less stretched */
        div[data-baseweb="input"] {
            max-width: 100%;
            border-radius: 0.75rem !important;
        }

        /* Improve spacing */
        div[data-testid="stTextInput"] {
            margin-bottom: 0.8rem;
        }

        /* ================= HIGH-QUALITY BUTTON STYLING ================= */

        /* Allow button wrapper to stretch */
        div[data-testid="stButton"],
        div[data-testid="stDownloadButton"] {
            width: 100%;
        }

        /* Base button container */
        button, 
        button[data-testid="baseButton-primary"], 
        button[data-testid="baseButton-secondary"], 
        button[data-testid="baseButton-tertiary"] {
            border-radius: 14px !important;
            min-height: 48px !important;
            padding: 0.65rem 1.6rem !important;
            font-family: 'Outfit', sans-serif !important;
            font-weight: 600 !important;
            font-size: 0.95rem !important;
            letter-spacing: 0.3px !important;
            display: inline-flex !important;
            align-items: center !important;
            justify-content: center !important;
            gap: 8px !important;
            cursor: pointer !important;
            border: none !important;
            outline: none !important;
            transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
        }

        /* Ensure button text renders crisp white for primary & secondary */
        button p, 
        button[data-testid="baseButton-primary"] p, 
        button[data-testid="baseButton-secondary"] p,
        button div[data-testid="stMarkdownContainer"] p,
        button span:not([data-testid="stIconMaterial"]) {
            color: #FFFFFF !important;
            font-family: 'Outfit', sans-serif !important;
            font-weight: 600 !important;
            font-size: 0.95rem !important;
            margin: 0 !important;
        }

        /* Primary Button (Electric Blue to Purple gradient) */
        button, 
        button[kind="primary"], 
        button[data-testid="baseButton-primary"] {
            background: linear-gradient(135deg, #0284C7 0%, #2563EB 40%, #7C3AED 100%) !important;
            border: 1px solid rgba(255, 255, 255, 0.18) !important;
            box-shadow: 0 4px 14px -2px rgba(37, 99, 235, 0.4), 0 2px 6px -1px rgba(124, 58, 237, 0.25) !important;
        }

        button:hover, 
        button[kind="primary"]:hover, 
        button[data-testid="baseButton-primary"]:hover {
            background: linear-gradient(135deg, #0369A1 0%, #1D4ED8 40%, #6D28D9 100%) !important;
            transform: translateY(-2px) !important;
            box-shadow: 0 8px 22px -2px rgba(37, 99, 235, 0.5), 0 4px 12px -2px rgba(124, 58, 237, 0.35) !important;
        }

        button:active, 
        button[kind="primary"]:active, 
        button[data-testid="baseButton-primary"]:active {
            transform: translateY(0) scale(0.99) !important;
        }

        /* Secondary Button (Indigo to Violet gradient) */
        button[kind="secondary"], 
        button[data-testid="baseButton-secondary"] {
            background: linear-gradient(135deg, #6366F1 0%, #7C3AED 100%) !important;
            border: 1px solid rgba(255, 255, 255, 0.18) !important;
            box-shadow: 0 4px 14px -2px rgba(99, 102, 241, 0.35), 0 2px 6px -1px rgba(124, 58, 237, 0.25) !important;
        }

        button[kind="secondary"]:hover, 
        button[data-testid="baseButton-secondary"]:hover {
            background: linear-gradient(135deg, #4F46E5 0%, #6D28D9 100%) !important;
            transform: translateY(-2px) !important;
            box-shadow: 0 8px 22px -2px rgba(99, 102, 241, 0.45), 0 4px 12px -2px rgba(124, 58, 237, 0.35) !important;
        }

        button[kind="secondary"]:active, 
        button[data-testid="baseButton-secondary"]:active {
            transform: translateY(0) scale(0.99) !important;
        }

        /* Tertiary Button (Clean elevated neutral) */
        button[kind="tertiary"], 
        button[data-testid="baseButton-tertiary"] {
            background: #FFFFFF !important;
            border: 1.5px solid #E2E8F0 !important;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05) !important;
        }

        button[kind="tertiary"] p,
        button[data-testid="baseButton-tertiary"] p,
        button[kind="tertiary"] div[data-testid="stMarkdownContainer"] p {
            color: #475569 !important;
            font-weight: 600 !important;
        }

        button[kind="tertiary"]:hover, 
        button[data-testid="baseButton-tertiary"]:hover {
            background: #F8FAFC !important;
            border-color: #CBD5E1 !important;
            transform: translateY(-1px) !important;
            box-shadow: 0 4px 10px rgba(0, 0, 0, 0.06) !important;
        }

        button[kind="tertiary"]:hover p,
        button[data-testid="baseButton-tertiary"]:hover p {
            color: #0F172A !important;
        }

        /* Better divider spacing */
        hr {
            margin-top: 1.2rem;
            margin-bottom: 1.2rem;
            border-color: #E2E8F0 !important;
            opacity: 0.6;
        }

        /* Streamlit Tabs active accent */
        div[data-testid="stTabs"] button[aria-selected="true"] {
            color: #7C3AED !important;
            border-bottom-color: #7C3AED !important;
        }

        </style>
        """,
        unsafe_allow_html=True
    )
