import streamlit as st
from src.screens.teacher import teacher_auth_screen, teacher_screen

def home_screen():
    """
    Dedicated Teacher Portal entry point.
    If logged in as teacher, displays dashboard; otherwise displays teacher auth screen.
    """
    if st.session_state.get('is_logged_in') and 'teacher_data' in st.session_state:
        teacher_screen()
    else:
        teacher_auth_screen()

