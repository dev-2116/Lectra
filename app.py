import streamlit as st
import os
from PIL import Image
from src.screens.teacher import teacher_screen, teacher_auth_screen

def main():
    logo_path = os.path.join(os.path.dirname(__file__), "logo.png")
    page_icon = Image.open(logo_path) if os.path.exists(logo_path) else "🎓"

    st.set_page_config(
        page_title="Lectra — AI Attendance System",
        page_icon=page_icon,
        layout="centered",
        initial_sidebar_state="collapsed",
    )

    if st.session_state.get('is_logged_in') and 'teacher_data' in st.session_state:
        teacher_screen()
    else:
        teacher_auth_screen()

if __name__ == "__main__":
    main()
