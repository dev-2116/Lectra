import streamlit as st
from PIL import Image
import numpy as np

@st.dialog('Captture or upload photos')
def add_phhotos_dialog():
    
    st.write("Add classroom photos to scan for attendance.")
    if 'photo_tab' not in st.session_state:
        st.session_state.photo_tab='camera'
    tab1,tab2=st.columns(2)

    with tab1:
        type_camera= 'primary' if st.session_state.photo_tab == 'camera' else 'tertiary'
        if st.button('Use Camera',icon='📷',type=type_camera,use_container_width=True):
            st.session_state.photo_tab='camera'
            st.rerun()
    with tab2:
        type_upload= 'primary' if st.session_state.photo_tab == 'upload' else 'tertiary'
        if st.button('Upload Photo',icon='📁',type=type_upload,use_container_width=True):
            st.session_state.photo_tab='Upload'
            st.rerun()

    if st.session_state.photo_tab=='camera':
        cam_input=st.camera_input("Take Snapshot")
        if cam_input:
            st.session_state.attendance_images.append(Image.open(cam_input))
            st.toast('Photo Captured')
            st.rerun()
    if st.session_state.photo_tab=='Upload':
        uploaded_file=st.file_uploader("Choose a photo", type=["jpg", "jpeg", "png"],accept_multiple_files=True,key='dialog_upload')
        if uploaded_file:
          for f in uploaded_file:
            st.session_state.attendance_images.append(Image.open(f))
          st.toast('Photo Uploaded')
          st.rerun()
    st.divider()
   