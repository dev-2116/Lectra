import streamlit as st


def _get_logo_b64():
    return ""


def header_home():
    st.html(
        """
        <div style="display:flex; flex-direction:column; align-items:center; gap:12px;
                    margin:18px 0 24px 0; text-align:center;">
            <div style="background:linear-gradient(135deg, #155DFC 0%, #0040C1 100%);
                        color:white; padding:18px 28px; border-radius:18px;
                        box-shadow:0 4px 16px rgba(21, 93, 252, 0.22); max-width:620px; width:100%;">
                <div style="font-size:2.6rem; line-height:1; margin-bottom:8px;">🏫</div>
                <div style="font-size:2.05rem; font-weight:800; line-height:1.2;
                            letter-spacing:.3px;">શ્રી ભીલવણ પ્રાથમિક શાળા</div>
                <div style="font-size:1.05rem; font-weight:600; opacity:.95; margin-top:4px;">
                    સ્માર્ટ હાજરી પત્રક
                </div>
            </div>
        </div>
        """,
    )


def header_dash():
    st.html(
        """
        <div style="display:flex; align-items:center; gap:14px; margin-bottom:18px;">
            <div style="background:#155DFC; color:white; width:46px; height:46px; border-radius:13px;
                        display:inline-flex; align-items:center; justify-content:center;
                        font-size:1.6rem; box-shadow:0 3px 10px rgba(21,93,252,.25); flex-shrink:0;">
                🏫
            </div>
            <div>
                <div style="font-size:1.35rem; font-weight:800; line-height:1.15; color:#155DFC;">
                    શ્રી ભીલવણ પ્રાથમિક શાળા
                </div>
                <div style="font-size:.82rem; color:#64748B; font-weight:600;">
                    સ્માર્ટ હાજરી પત્રક
                </div>
            </div>
        </div>
        """,
    )
