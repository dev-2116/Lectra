<h1 align="center">Lectra — AI-Powered Attendance System</h1>

<p align="center">
  <strong>Lectra (Lecture + Technology)</strong> — Take attendance in seconds using
  <strong>InsightFace (SCRFD + ArcFace)</strong> deep-learning face recognition.
</p>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#tech-stack">Tech Stack</a> •
  <a href="#architecture">Architecture</a> •
  <a href="#-face-recognition-pipeline">Recognition Pipeline</a> •
  <a href="#-getting-started">Getting Started</a> •
  <a href="#-migrating-from-the-dlib-version">Migration</a> •
  <a href="#-deployment">Deployment</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white" alt="Streamlit"/>
  <img src="https://img.shields.io/badge/Supabase-3FCF8E?style=for-the-badge&logo=supabase&logoColor=white" alt="Supabase"/>
  <img src="https://img.shields.io/badge/InsightFace-SCRFD_+_ArcFace-008080?style=for-the-badge" alt="InsightFace"/>
</p>

---

## 🎯 What is Lectra?

Lectra (**Lecture + Technology**) is an **AI-powered attendance management system** built for teachers. Instead of manual roll calls, teachers upload **3–5 classroom photographs** — Lectra's AI detects every face with **SCRFD**, computes **512D ArcFace embeddings**, and matches them against enrolled students by **cosine similarity**.

- 📸 **Snap 3–5 photos** → AI detects faces → attendance sheet ready for review
- 🔍 **Uncertain matches go to a manual verification queue** — accuracy is prioritized over automatic coverage

---

## ✨ Features

### 👨‍🏫 Teacher Portal

| Feature | Description |
|---------|-------------|
| **Dedicated Auth** | Secure teacher sign-in and registration (bcrypt-hashed passwords) |
| **Class Management** | Create classes (Standard — Division) with unique class codes |
| **In-Class Student Registration** | Register students with name, class-unique roll number, and **1–5 face photos** |
| **Multi-Photo Attendance** | Upload **up to 5 photos per session**; recognition is aggregated across all photos and each student is counted **at most once** |
| **Small-Face Support** | Automatic **overlapping image tiling** second pass finds distant/small faces in large (e.g. 1920×1080) classroom photos |
| **Quality Checks** | Detection-score, minimum-size, blur and lighting filters before recognition |
| **Manual Verification Queue** | Matches below the confident threshold are shown with face crops + similarity for teacher confirmation — never silently marked |
| **Editable Review Sheet** | Final P/A table is editable before saving |
| **Excel Export (.xlsx)** | Formatted attendance sheets with Roll Number, Name, Mark (P/A), Status and Detection Source |
| **Reports & History** | Session history with per-session rates, trend charts, filters, view/delete/export |

---

## 🛠 Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend** | [Streamlit](https://streamlit.io) — modern light-slate SaaS UI, Inter typography |
| **Face Detection** | **SCRFD** (`det_10g`) via [InsightFace](https://github.com/deepinsight/insightface) |
| **Face Recognition** | **ArcFace** (`w600k_r50`) — 512D embeddings, cosine similarity matching |
| **Database** | [Supabase](https://supabase.com) — PostgreSQL with real-time APIs |
| **Auth** | [bcrypt](https://github.com/pyca/bcrypt) — secure password hashing |
| **Data Export** | [OpenPyXL](https://openpyxl.readthedocs.io/) — styled Excel (.xlsx) reports |

---

## 🏗 Architecture

```
lectra/
├── app.py                          # Teacher Portal entry point
├── requirements.txt                # Python dependencies
├── packages.txt                    # System packages (HF Spaces / cloud deploy)
├── migrations/                     # Supabase SQL migrations (SMS & notification logs)
│
├── src/
│   ├── screens/
│   │   └── teacher.py              # Auth, dashboard, students, attendance, reports, SMS
│   │
│   ├── services/
│   │   └── sms_service.py          # Fast2SMS BulkV2 + TRAI DLT + +91 validation
│   │
│   ├── components/
│   │   └── header.py               # School header block
│   │
│   ├── pipelines/
│   │   └── face_pipeline.py        # SCRFD detection, tiling, quality checks,
│   │                               # ArcFace 512D embeddings, cosine matching,
│   │                               # multi-photo session aggregation
│   │
│   ├── database/
│   │   ├── config.py               # Supabase client initialization
│   │   └── db.py                   # Students, classes, attendance CRUD + fallbacks
│   │
│   ├── ui/
│   │   └── base_layout.py          # Design system: theme CSS + card/pill helpers
│   │
│   └── utils/
│       ├── embedding_format.py     # 512D embedding storage format (JSONB)
│       └── excel_export.py         # Excel export helpers
```

---

## 🚀 Getting Started

### Prerequisites

- Python 3.10+
- Internet access on first run (the `buffalo_l` model pack, ~330 MB, is downloaded automatically to `~/.insightface/models`)
- A [Supabase](https://supabase.com) project with the tables below

<details>
<summary>📦 Supabase Database Schema</summary>

```sql
-- Teachers table
CREATE TABLE teachers (
  teacher_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  username TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  password TEXT NOT NULL
);

-- Students table (face_embedding is a JSONB payload, see below)
CREATE TABLE students (
  student_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name TEXT NOT NULL,
  roll_no TEXT,
  face_embedding JSONB
);

-- Classes table
CREATE TABLE classes (
  class_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  class_code TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  teacher_id BIGINT REFERENCES teachers(teacher_id)
);

-- Student-Class enrollment (with class-specific roll number)
CREATE TABLE class_students (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  student_id BIGINT REFERENCES students(student_id),
  class_id BIGINT REFERENCES classes(class_id),
  roll_no TEXT,
  UNIQUE(student_id, class_id)
);

-- Attendance logs
CREATE TABLE attendance_logs (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  student_id BIGINT REFERENCES students(student_id),
  class_id BIGINT REFERENCES classes(class_id),
  timestamp TIMESTAMPTZ,
  is_present BOOLEAN DEFAULT FALSE
);
```

**No schema change is required when upgrading from the dlib version** — the new
512D payload is stored in the same `face_embedding` JSONB column.

</details>

### Face embedding storage format

`students.face_embedding` stores a JSONB object with one embedding per enrollment photo:

```json
{
  "model": "buffalo_l",
  "dim": 512,
  "updated_at": "2026-11-30T18:20:11",
  "embeddings": [[0.012, -0.033, "… 512 floats"], ["… one per photo"]]
}
```

At recognition time a per-student **centroid** (normalized mean of all enrollment
embeddings) is compared against every detected face by **cosine similarity**.

### Quick Start

1. **Configure Supabase credentials** — copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`:
   ```toml
   supabase_url = "https://your-project.supabase.co"
   supabase_key = "your-supabase-anon-key"
   ```
2. **Install & run**
   ```bash
   pip install -r requirements.txt
   streamlit run app.py
   ```
   The first run downloads the recognition models (~330 MB, one time).
3. The app opens at `http://localhost:8501` 🎉

### Recommended workflow (accuracy first)

1. **Enroll each student with 3–5 photos** (slightly different angles/distance; sharp, front-facing, well-lit).
2. Take attendance with **3–5 classroom photos** in one session.
3. Check the **Manual Verification Queue** — confirm only matches you can visually verify.
4. Adjust the final sheet (P/A) if needed, then **Confirm & Save**.

---

## 🧠 Face Recognition Pipeline

```
Upload 3–5 photos → EXIF fix → SCRFD detection (full image)
    → [if large photo & small/few faces] overlapping tile pass (25% overlap) + NMS merge
    → quality filters (det score ≥ 0.5, face ≥ 36 px, blur, lighting)
    → ArcFace 512D embedding per face
    → cosine similarity vs. per-student centroid (from all enrollment photos)
    → aggregate across photos, one verdict per student
```

**Matching tiers (configurable in `src/pipelines/face_pipeline.py`):**

| Cosine similarity | Verdict |
|---|---|
| ≥ **0.45** (`CONFIDENT_SIMILARITY`) | Auto-marked **Present** |
| **0.32 – 0.45** (`REVIEW_SIMILARITY` … confident) | **Manual verification queue** — shown with face crop, similarity and photo number |
| < **0.32** | Unmatched (treated as absent, listed under "Unmatched faces") |

Duplicate prevention: a student is aggregated to a **single verdict per session** across
all photos, and `create_attendance` drops duplicate rows per student at insert time.

---

## 🔁 Migrating from the dlib version

- The old dlib + SVM pipeline (128D embeddings, `scikit-learn`, `dlib-bin`,
  `face_recognition_models`) has been **completely removed**.
- Students with legacy 128D embeddings are **detected and flagged** ("Re-enroll
  required" on the Students page); they are never matched and never mis-marked.
- **Re-enroll their faces** (Edit → upload new photos) to switch them to ArcFace 512D.
- Student records, classes and attendance history are untouched.

---

## ☁️ Deployment

### Hugging Face Spaces (Recommended — Free, 16 GB RAM)

1. Create a new Space at [huggingface.co/new-space](https://huggingface.co/new-space), SDK = **Streamlit**
2. Connect this GitHub repo
3. Add secrets in Space Settings: `supabase_url`, `supabase_key`
4. `packages.txt` installs the system libraries; the model pack downloads on first start

### Streamlit Community Cloud (Free, ~1 GB RAM)

1. Go to [share.streamlit.io](https://share.streamlit.io), connect the repo, set `app.py` as main file
2. Add secrets in the app settings
3. Note: CPU-only and ~1 GB RAM — recognition of full-classroom photos will be slow; HF Spaces (16 GB) is the better fit

---

## 📩 SMS Absence Notifications (Fast2SMS + Indian DLT)

Lectra automatically notifies parents/guardians via **Fast2SMS (`bulkV2`)** when a teacher confirms attendance and a student is marked **Absent**:

1. **Run the Supabase SQL migration** — execute `migrations/001_sms_notifications.sql` in your Supabase SQL Editor to add `parent_mobile` and `sms_consent` to `students` and create the `sms_notification_logs` table (with per-session duplicate-prevention unique indexing).
2. **Set environment variables** (copy `.env.example` to `.env` or set in your host environment — never commit secrets):
   - `FAST2SMS_API_KEY`: Your Fast2SMS Dev API key
   - `FAST2SMS_ROUTE`: `dlt` (recommended), `dlt_manual`, or `q`
   - `FAST2SMS_SENDER_ID`: Your TRAI DLT-approved 6-character Sender ID
   - `FAST2SMS_DLT_MESSAGE_ID`: Fast2SMS DLT Manager Message ID (for `route=dlt`)
   - `FAST2SMS_DLT_TEMPLATE_ID` & `FAST2SMS_DLT_ENTITY_ID`: 19-digit DLT Content Template ID and Principal Entity ID (for `route=dlt_manual`)
   - `FAST2SMS_TEMPLATE_TEXT`: Approved SMS text with `{student_name}`, `{class_name}`, `{date}`, `{status}`
3. **TRAI DLT Template Variables** (for `route=dlt`):
   - Variable 1 (`{#var#}`): Student Name
   - Variable 2 (`{#var#}`): Class / Subject
   - Variable 3 (`{#var#}`): Date (`DD-MM-YYYY`)
   - Variable 4 (`{#var#}`): Attendance Status (`Absent`)

---

## ⚠️ Accuracy Notes (honest expectations)

- Recognition accuracy depends on photo quality: faces below ~36 px, heavy motion
  blur, extreme angles or bad lighting are filtered by the quality checks instead
  of being guessed.
- Thresholds are deliberately **conservative** — expect some students to land in
  the manual verification queue rather than auto-marked. That is by design:
  **accuracy over automatic coverage**.
- The system is **not 100% accurate**; the teacher always reviews and confirms
  the final sheet before saving.

---

<p align="center">
  <strong>Lectra Personal Workspace</strong>
</p>
