import streamlit as st
import segno
import io

@st.dialog("Share Class Link & Code")
def share_class_dialogue(class_name, class_code):
    app_domain = "lectra.streamlit.app"
    join_url = f"{app_domain}/?join-code={class_code}"

    # Generate QR code
    st.header("Scan to Join")
    qr = segno.make(join_url)
    buffer = io.BytesIO()
    qr.save(buffer, kind='png', scale=10, border=1)
   
    col1, col2 = st.columns(2)
    with col1:
        st.markdown(f"### Class Code: `{class_code}`")
        st.code(class_code, language='text')
        st.markdown("### Direct Join Link")
        st.code(join_url, language='text')
        st.info('Share this Class Code or link with students via WhatsApp, Email, or LMS')
    with col2:
        st.markdown("### Scan QR Code")
        st.image(buffer.getvalue(), caption=f'Scan to join {class_name}')

# Legacy alias
share_subject_dialogue = share_class_dialogue
