import streamlit as st
from src.screens.teacher import teacher_screen, teacher_auth_screen

def main():
    page_icon = "🏫"
    is_logged = bool(st.session_state.get('is_logged_in') and 'teacher_data' in st.session_state)

    st.set_page_config(
        page_title="શ્રી ભીલવણ પ્રાથમિક શાળા — સ્માર્ટ હાજરી પત્રક",
        page_icon=page_icon,
        layout="wide",
        initial_sidebar_state="expanded" if is_logged else "collapsed",
    )

    if st.session_state.get('is_logged_in') and 'teacher_data' in st.session_state:
        teacher_screen()
    else:
        teacher_auth_screen()

if __name__ == "__main__":
    main()
