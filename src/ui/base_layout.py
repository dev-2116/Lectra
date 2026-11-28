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

        /* Title styling */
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

        p, label, span {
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

        /* Primary and secondary button styling matching Lectra logo */
        button, button[data-testid="baseButton-primary"] {
            border-radius: 1.25rem !important;
            background: linear-gradient(135deg, #0080FF 0%, #7C3AED 100%) !important;
            color: #FFFFFF !important;
            padding: 10px 22px !important;
            border: none !important;
            transition: all 0.25s ease-in-out !important;
            font-weight: 600 !important;
            font-family: 'Outfit', sans-serif !important;
            box-shadow: 0 4px 14px rgba(0, 128, 255, 0.3) !important;
        }

        button:hover, button[data-testid="baseButton-primary"]:hover {
            transform: translateY(-2px) scale(1.02) !important;
            box-shadow: 0 6px 20px rgba(124, 58, 237, 0.42) !important;
        }

        button[kind="secondary"], button[data-testid="baseButton-secondary"] {
            background: linear-gradient(135deg, #7C3AED 0%, #4F46E5 100%) !important;
            color: #FFFFFF !important;
            box-shadow: 0 4px 14px rgba(124, 58, 237, 0.28) !important;
        }

        button[kind="secondary"]:hover, button[data-testid="baseButton-secondary"]:hover {
            transform: translateY(-2px) scale(1.02) !important;
            box-shadow: 0 6px 20px rgba(79, 70, 229, 0.4) !important;
        }

        button[kind="tertiary"], button[data-testid="baseButton-tertiary"] {
            background: #F1F5F9 !important;
            color: #475569 !important;
            border: 1px solid #CBD5E1 !important;
            box-shadow: none !important;
        }

        button[kind="tertiary"]:hover, button[data-testid="baseButton-tertiary"]:hover {
            background: #E2E8F0 !important;
            color: #0F172A !important;
            transform: translateY(-1px) !important;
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
