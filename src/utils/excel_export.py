import io
import pandas as pd
from datetime import datetime

def format_attendance_for_export(records):
    """
    Formats a list of attendance records or a dataframe into a clean,
    Roll-Number sorted DataFrame with Gujarati & English column markings.
    """
    rows = []
    for r in records:
        sid = r.get('ID') or r.get('student_id') or r.get('Roll No') or r.get('રોલ નંબર') or 0
        try:
            roll_no = int(sid)
        except (ValueError, TypeError):
            roll_no = sid

        name = (r.get('Name') or r.get('name') or r.get('Student Name') or
                r.get('વિદ્યાર્થીનું નામ') or 'Unknown')
        
        is_present = False
        if 'is_present' in r:
            is_present = bool(r['is_present'])
        elif 'Status' in r or 'સ્થિતિ' in r:
            status_val = str(r.get('Status') or r.get('સ્થિતિ') or '')
            is_present = 'Present' in status_val or 'હાજર' in status_val or status_val.strip().upper() == 'P'
        elif 'Attendance' in r or 'Mark' in r or 'હાજરી' in r:
            m = str(r.get('Attendance') or r.get('Mark') or r.get('હાજરી') or '').strip().upper()
            is_present = m == 'P' or 'હાજર' in m

        mark = 'P' if is_present else 'A'
        status_text = 'હાજર (Present)' if is_present else 'ગેરહાજર (Absent)'

        row = {
            'રોલ નંબર (Roll No)': roll_no,
            'વિદ્યાર્થીનું નામ (Student Name)': name,
            'હાજરી (Mark)': mark,
            'સ્થિતિ (Status)': status_text,
        }
        
        source = r.get('Source') or r.get('Detection Source') or r.get('ઓળખ સ્ત્રોત')
        if source:
            row['ઓળખ સ્ત્રોત (Source)'] = source
        ts = r.get('timestamp') or r.get('Date & Time') or r.get('તારીખ અને સમય')
        if ts:
            row['તારીખ અને સમય (Date & Time)'] = ts
        cls_val = r.get('Class') or r.get('Subject') or r.get('ધોરણ/વર્ગ')
        if cls_val:
            row['ધોરણ/વર્ગ (Class)'] = cls_val
            
        rows.append(row)

    df = pd.DataFrame(rows)
    if not df.empty and 'રોલ નંબર (Roll No)' in df.columns:
        try:
            df = df.sort_values(by='રોલ નંબર (Roll No)', ascending=True)
        except Exception:
            pass

    return df


def generate_excel_bytes(df, sheet_name="હાજરી_પત્રક"):
    """
    Generates bytes for an .xlsx Excel workbook from a DataFrame.
    """
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    return output.getvalue()
