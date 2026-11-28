@echo off
set STREAMLIT_CLIENT_TOOLBAR_MODE=viewer
echo Starting Lectra Streamlit server on localhost...
call .\.venv\Scripts\activate.bat
streamlit run app.py
