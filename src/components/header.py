import streamlit as st
import os
import base64

def _get_logo_b64():
    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(os.path.dirname(current_dir))
    logo_path = os.path.join(project_root, "logo.png")
    if os.path.exists(logo_path):
        with open(logo_path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")
    return ""

def header_home():
    logo_b64 = _get_logo_b64()
    logo_src = f"data:image/png;base64,{logo_b64}" if logo_b64 else "logo.png"

    st.markdown(f"""
        <div style="display: flex; flex-direction: column; align-items: center; justify-content: center; margin-bottom: 25px; margin-top: 15px">
            <div style="background: #000000; padding: 14px 28px; border-radius: 22px; box-shadow: 0 10px 25px -5px rgba(0, 128, 255, 0.22), 0 8px 10px -6px rgba(124, 58, 237, 0.22); border: 1.5px solid rgba(124, 58, 237, 0.35); display: flex; align-items: center; justify-content: center;">
                <img src="{logo_src}" height="105px" style="object-fit: contain;">
            </div>
            <h1 style="text-align: center; margin-top: 14px; margin-bottom: 2px; font-size: 2.6rem; font-weight: 800; background: linear-gradient(135deg, #0080FF 0%, #7C3AED 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; font-family: 'Outfit', sans-serif; letter-spacing: 1px;">LECTRA</h1>
            <p style="text-align: center; color: #64748B; font-size: 1.05rem; font-weight: 600; margin-top: 2px; letter-spacing: 0.5px; font-family: 'Outfit', sans-serif;">
                Lecture + Technology &bull; AI Attendance System
            </p>
        </div>
    """, unsafe_allow_html=True)

def header_dash():
    logo_b64 = _get_logo_b64()
    logo_src = f"data:image/png;base64,{logo_b64}" if logo_b64 else "logo.png"

    st.markdown(f"""
        <div style="display: flex; align-items: center; justify-content: center; gap: 14px; margin-bottom: 20px; padding: 6px 0;">
            <div style="background: #000000; padding: 6px 14px; border-radius: 14px; box-shadow: 0 4px 14px rgba(0, 128, 255, 0.18); border: 1px solid rgba(124, 58, 237, 0.3); display: flex; align-items: center;">
                <img src="{logo_src}" height="48px" style="object-fit: contain;">
            </div>
            <div style="display: flex; flex-direction: column;">
                <span style="font-size: 1.85rem; font-weight: 800; line-height: 1.1; background: linear-gradient(135deg, #0080FF 0%, #7C3AED 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; font-family: 'Outfit', sans-serif;">LECTRA</span>
                <span style="font-size: 0.8rem; color: #64748B; font-weight: 600; letter-spacing: 0.5px; font-family: 'Outfit', sans-serif;">Lecture + Technology</span>
            </div>
        </div>
    """, unsafe_allow_html=True)
