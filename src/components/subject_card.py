import streamlit as st

def class_card(name, code, section=None, stats=None, footer_callback=None):

    section_html = ""
    if section:
        section_html = f"""
<p style="
margin-top: 6px;
margin-bottom: 12px;
color: #64748B;
font-size: 0.92rem;
font-family: 'Outfit', sans-serif;
">
Section &bull; <b>{section}</b>
</p>
"""

    html = f"""
<div style="
background: #FFFFFF;
border-radius: 18px;
border: 1px solid #E2E8F0;
padding: 24px;
margin-bottom: 18px;
box-shadow: 0 4px 20px rgba(0, 128, 255, 0.06);
transition: all 0.2s ease-in-out;
">

<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom: {'6px' if not section else '0'};">
<h3 style="margin:0; color:#0F172A; font-size:1.35rem; font-family:'Outfit',sans-serif; font-weight:700;">
{name}
</h3>
<span style="
background: linear-gradient(135deg, rgba(0, 128, 255, 0.12), rgba(124, 58, 237, 0.12));
color: #6D28D9;
border: 1px solid rgba(124, 58, 237, 0.2);
padding: 5px 12px;
border-radius: 10px;
font-weight: 600;
font-size: 0.85rem;
font-family: 'Outfit', sans-serif;
">
{code}
</span>
</div>
{section_html}
"""

    if stats:
        html += '<div style="display:flex; gap:10px; margin-top:14px; flex-wrap:wrap;">'

        for icon, label, value in stats:
            html += f"""
<div style="
background: #F8FAFC;
border: 1px solid #E2E8F0;
padding: 6px 14px;
border-radius: 999px;
font-size: 0.85rem;
color: #334155;
font-family: 'Outfit', sans-serif;
font-weight: 500;
">
{icon} <b>{value}</b> {label}
</div>
"""

        html += "</div>"

    html += "</div>"

    st.markdown(html, unsafe_allow_html=True)

    if footer_callback:
        footer_callback()

# Legacy alias
subject_card = class_card
