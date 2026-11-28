import streamlit as st
from datetime import datetime
from src.database.db import create_attendance
from src.utils.excel_export import format_attendance_for_export, generate_excel_bytes

def show_attendance_results(df, logs):
    st.write('### 📋 Review Attendance')
    
    # Format and sort roll number wise
    records = df.to_dict(orient='records')
    formatted_df = format_attendance_for_export(records)
    
    # Display the table
    st.dataframe(formatted_df, hide_index=True, width='stretch')

    # Attendance summary stats
    total_students = len(formatted_df)
    present_count = len(formatted_df[formatted_df['Mark'] == 'P']) if not formatted_df.empty else 0
    absent_count = total_students - present_count

    lunch_count = len(formatted_df[formatted_df['Meal'].astype(str).str.contains('🖐🏻')]) if not formatted_df.empty and 'Meal' in formatted_df.columns else 0
    snacks_count = len(formatted_df[formatted_df['Meal'].astype(str).str.contains('✊🏻')]) if not formatted_df.empty and 'Meal' in formatted_df.columns else 0

    st.info(f"📊 **Attendance**: Total: {total_students} | Present (P): {present_count} | Absent (A): {absent_count}\n\n🍱 **Meal Choices**: 🖐🏻 Lunch: {lunch_count} | ✊🏻 Snacks: {snacks_count}")

    # Generate Excel sheet bytes
    excel_data = generate_excel_bytes(formatted_df, sheet_name="Attendance_Sheet")
    file_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    col1, col2, col3 = st.columns([1, 1.5, 1.5], vertical_alignment='center')

    with col1:
        if st.button('🗑️ Discard', width='stretch'):
            st.session_state.attendance_results = None
            st.session_state.attendance_images = []
            st.session_state.pop('face_attendance_results', None)
            st.session_state.pop('voice_attendance_results', None)
            st.rerun()

    with col2:
        st.download_button(
            label="📥 Download Excel (.xlsx)",
            data=excel_data,
            file_name=f"Attendance_RollWise_{file_timestamp}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="secondary",
            width='stretch'
        )

    with col3:
        if st.button('✅ Confirm & Save', width='stretch', type='primary'):
            try:
                create_attendance(logs)
                st.toast('Attendance saved successfully!')
                st.session_state.attendance_images = []
                st.session_state.attendance_results = None
                st.session_state.pop('face_attendance_results', None)
                st.session_state.pop('voice_attendance_results', None)
                st.rerun()
            except Exception as e:
                st.error(f'Sync failed: {e}')


@st.dialog("Capture or upload photos")
def add_photos_dialog(df, logs):
    show_attendance_results(df, logs)
