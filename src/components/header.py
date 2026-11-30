import base64
import os

import streamlit as st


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
    st.html(
        f"""
        <div style="display:flex; flex-direction:column; align-items:center; gap:14px;
                    margin:18px 0 22px 0;">
            <div style="display:flex; align-items:center; gap:16px;">
                <div style="background:#020618; padding:10px 18px; border-radius:16px;
                            border:1px solid rgba(21,93,252,.35); display:inline-flex;
                            align-items:center; justify-content:center;">
                    <img src="{logo_src}" height="64px" style="object-fit:contain;">
                </div>
                <div>
                    <div style="font-size:2.3rem; font-weight:800; line-height:1.1;
                                color:#155DFC; letter-spacing:.5px;">LECTRA</div>
                    <div style="font-size:.95rem; color:#64748B; font-weight:600;">
                        Lecture + Technology &bull; AI Attendance System</div>
                </div>
            </div>
        </div>
        """,
    )


def header_dash():
    logo_b64 = _get_logo_b64()
    logo_src = f"data:image/png;base64,{logo_b64}" if logo_b64 else "logo.png"
    st.html(
        f"""
        <div style="display:flex; align-items:center; gap:12px; margin-bottom:18px;">
            <div style="background:#020618; padding:7px 12px; border-radius:13px;
                        border:1px solid rgba(21,93,252,.35); display:inline-flex;
                        align-items:center; justify-content:center;">
                <img src="{logo_src}" height="36px" style="object-fit:contain;">
            </div>
            <div>
                <div style="font-size:1.4rem; font-weight:800; line-height:1.1;
                            color:#155DFC; letter-spacing:.5px;">LECTRA</div>
                <div style="font-size:.76rem; color:#64748B; font-weight:600;">Smart Attendance</div>
            </div>
        </div>
        """,
    )
