import io
import pandas as pd
from datetime import datetime

def format_attendance_for_export(records):
    """
    Formats a list of attendance records or a dataframe into a clean,
    Roll-Number sorted DataFrame with 'P' and 'A' markings.
    """
    rows = []
    for r in records:
        # Determine student id / roll no
        sid = r.get('ID') or r.get('student_id') or r.get('Roll No') or 0
        try:
            roll_no = int(sid)
        except (ValueError, TypeError):
            roll_no = sid

        name = r.get('Name') or r.get('name') or r.get('Student Name') or 'Unknown'
        
        # Determine presence status
        is_present = False
        if 'is_present' in r:
            is_present = bool(r['is_present'])
        elif 'Status' in r:
            is_present = 'Present' in str(r['Status']) or str(r['Status']).strip().upper() == 'P'
        elif 'Attendance' in r:
            is_present = str(r['Attendance']).strip().upper() == 'P'

        mark = 'P' if is_present else 'A'
        status_text = 'Present' if is_present else 'Absent'
        
        # Meal choice: 🖐🏻 (Lunch), ✊🏻 (Snacks), 🖐🏻✊🏻 (Both), or '-' (None / Absent)
        meal = r.get('Meal') or r.get('meal') or '-'
        if not is_present:
            meal = '-'

        row = {
            'Roll No': roll_no,
            'Student Name': name,
            'Mark': mark,
            'Meal': meal,
            'Status': status_text,
        }
        
        if 'Source' in r:
            row['Detection Source'] = r['Source']
        if 'timestamp' in r:
            row['Date & Time'] = r['timestamp']
        if 'Class' in r:
            row['Class'] = r['Class']
        elif 'Subject' in r:
            row['Class'] = r['Subject']
            
        rows.append(row)

    df = pd.DataFrame(rows)
    if not df.empty and 'Roll No' in df.columns:
        # Sort numerically by Roll No
        df = df.sort_values(by='Roll No', ascending=True)

    return df


def generate_excel_bytes(df, sheet_name="Attendance"):
    """
    Generates bytes for an .xlsx Excel workbook from a DataFrame.
    """
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    return output.getvalue()
