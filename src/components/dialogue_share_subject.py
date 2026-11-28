import streamlit as st
import segno
import io

@st.dialog("Share Class Link")
def share_subject_dialogue(subject_name, subject_code):
    app_domain="lectra.streamlit.app"
    join_url=f"{app_domain}/?join-code={subject_code}"

    # Generate QR code
    st.header("Scan to join")
    qr = segno.make(join_url)
    buffer = io.BytesIO()
    qr.save(buffer, kind='png',scale=10,border=1)
   
    col1,col2=st.columns(2)
    with col1:
        st.markdown("### copy link")
        st.code(join_url,language='text')
        st.code(subject_code,language='text')
        st.info('Copy this link to share on Whatsapp or Email')
    with col2:
        st.markdown("### or scan QR code")
        st.image(buffer.getvalue(),caption='QRcode for class joinig ')
