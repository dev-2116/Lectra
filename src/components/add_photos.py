import streamlit as st
from PIL import Image, ImageOps
import numpy as np

@st.dialog('Capture or upload photos')
def add_phhotos_dialog():
    
    st.write("Add classroom photos to scan for attendance.")
    if 'photo_tab' not in st.session_state:
        st.session_state.photo_tab='camera'
    tab1,tab2=st.columns(2)

    with tab1:
        type_camera= 'primary' if st.session_state.photo_tab == 'camera' else 'tertiary'
        if st.button('Use Camera',icon='📷',type=type_camera,width='stretch'):
            st.session_state.photo_tab='camera'
            st.rerun()
    with tab2:
        type_upload= 'primary' if st.session_state.photo_tab == 'upload' else 'tertiary'
        if st.button('Upload Photo',icon='📁',type=type_upload,width='stretch'):
            st.session_state.photo_tab='upload'
            st.rerun()

    if st.session_state.photo_tab=='camera':
        cam_input=st.camera_input("Take Snapshot")
        if cam_input:
            img = ImageOps.exif_transpose(Image.open(cam_input))
            st.session_state.attendance_images.append(img)
            st.toast('Photo Captured')
            st.rerun()
    if st.session_state.photo_tab=='upload':
        uploaded_file=st.file_uploader("Choose a photo", type=["jpg", "jpeg", "png"],accept_multiple_files=True,key='dialog_upload')
        if uploaded_file:
          for f in uploaded_file:
            img = ImageOps.exif_transpose(Image.open(f))
            st.session_state.attendance_images.append(img)
          st.toast('Photo Uploaded')
          st.rerun()
    st.divider()
   
