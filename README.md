<p align="center">
  <img src="logo.png" width="220" alt="Lectra Logo"/>
</p>

<h1 align="center">Lectra — AI-Powered Attendance System</h1>

<p align="center">
  <strong>Lectra (Lecture + Technology)</strong> — Take attendance in seconds using Face Recognition & Voice Recognition powered by AI.
</p>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#tech-stack">Tech Stack</a> •
  <a href="#architecture">Architecture</a> •
  <a href="#getting-started">Getting Started</a> •
  <a href="#deployment">Deployment</a> •
  <a href="#screenshots">Screenshots</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white" alt="Streamlit"/>
  <img src="https://img.shields.io/badge/Supabase-3FCF8E?style=for-the-badge&logo=supabase&logoColor=white" alt="Supabase"/>
  <img src="https://img.shields.io/badge/dlib-Face%20Recognition-008080?style=for-the-badge" alt="dlib"/>
</p>

---

## 🎯 What is Lectra?

Lectra (**Lecture + Technology**) is an **AI-powered attendance management system** built for teachers and students. Instead of manual roll calls, teachers can simply **upload a class photo** or **record audio** — and Lectra's AI will automatically identify who's present.

- 📸 **Snap a photo** → AI detects faces → Attendance marked
- 🎤 **Record audio** → AI recognizes voices → Attendance marked
- 🔗 **Share a QR code** → Students join your class instantly

---

## ✨ Features

### 👨‍🏫 Teacher Portal
| Feature | Description |
|---------|-------------|
| **Face-Based Attendance** | Upload or capture class photos — AI identifies enrolled students using face recognition |
| **Hand Gesture Meal Detection** | Detects student raised hand gestures for school meal tracking (🖐🏻 Lunch, ✊🏻 Snacks, 🖐🏻✊🏻 Both) |
| **Voice-Based Attendance** | Record classroom audio — AI identifies students by their voice signatures |
| **Class Management** | Create classes with unique class codes, track enrolled students and session counts |
| **QR Code Sharing** | Generate QR codes & shareable links for students to join classes instantly |
| **Attendance Records** | View full attendance history with present/total stats per session |
| **Multi-Photo Support** | Add multiple photos for better accuracy before running analysis |

### 👩‍🎓 Student Portal
| Feature | Description |
|---------|-------------|
| **Face ID Login** | Login using your face — no passwords needed |
| **Quick Registration** | New students register with just a selfie + name + optional voice sample |
| **Class Enrollment** | Join classes via class code, QR scan, or shareable link |
| **Attendance Tracking** | View personal attendance stats per class |
| **Auto-Enroll via Link** | Click a shared link → automatically enrolled in the class |

---

## 🛠 Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend** | [Streamlit](https://streamlit.io) — Python-based interactive web UI |
| **Database** | [Supabase](https://supabase.com) — PostgreSQL with real-time APIs |
| **Face Recognition** | [dlib](http://dlib.net/) + SVM Classifier — detect & identify faces |
| **Voice Recognition** | [Resemblyzer](https://github.com/resemble-ai/Resemblyzer) — speaker verification via voice embeddings |
| **Audio Processing** | [Librosa](https://librosa.org/) — audio segmentation & preprocessing |
| **QR Generation** | [Segno](https://segno.readthedocs.io/) — generate class join QR codes |
| **Auth** | [bcrypt](https://github.com/pyca/bcrypt) — secure password hashing for teachers |

---

## 🏗 Architecture

```
lectra/
├── app.py                          # Entry point — routing & page config
├── requirements.txt                # Python dependencies
├── .gitignore
│
├── src/
│   ├── screens/                    # Page-level screens
│   │   ├── home_screen.py          # Landing page (Student/Teacher selector)
│   │   ├── teacher.py              # Teacher login, dashboard, attendance
│   │   └── student_screen.py       # Student Face ID login, dashboard
│   │
│   ├── components/                 # Reusable UI components
│   │   ├── header.py               # App header/logo
│   │   ├── footer.py               # App footer
│   │   ├── class_card.py           # Class display card
│   │   ├── attendance_result.py    # Attendance results table + confirm/discard
│   │   ├── add_photos.py           # Photo upload/capture dialog
│   │   ├── voice_attendance.py     # Voice attendance recording dialog
│   │   ├── auto_enroll.py          # Auto-enrollment via shared link
│   │   ├── dialogue_create_class.py
│   │   ├── dialogue_enroll_class.py
│   │   └── dialogue_share_class.py
│   │
│   ├── pipelines/                  # AI/ML pipelines
│   │   ├── face_pipeline.py        # Face detection, embedding, SVM training
│   │   └── voice_pipeline.py       # Voice embedding, speaker identification
│   │
│   ├── database/                   # Database layer
│   │   ├── config.py               # Supabase client initialization
│   │   └── db.py                   # All CRUD operations
│   │
│   └── ui/                         # Styling & layout
│       └── base_layout.py          # Custom CSS themes & typography
```

---

## 🚀 Getting Started

### Prerequisites

- Python 3.10+
- [CMake](https://cmake.org/download/) (required for dlib)
- A [Supabase](https://supabase.com) project with the following tables:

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

-- Students table
CREATE TABLE students (
  student_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name TEXT NOT NULL,
  face_embedding JSONB,
  voice_embedding JSONB
);

-- Classes table (Teacher has class name & unique class code)
CREATE TABLE classes (
  class_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  class_code TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  teacher_id BIGINT REFERENCES teachers(teacher_id)
);

-- Student-Class enrollment
CREATE TABLE class_students (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  student_id BIGINT REFERENCES students(student_id),
  class_id BIGINT REFERENCES classes(class_id),
  UNIQUE(student_id, class_id)
);

-- Attendance logs
CREATE TABLE attendance_logs (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  student_id BIGINT REFERENCES students(student_id),
  class_id BIGINT REFERENCES classes(class_id),
  timestamp TIMESTAMPTZ,
  is_present BOOLEAN DEFAULT FALSE,
  meal TEXT DEFAULT '-'
);

-- 🔄 Optional Migration (if upgrading an existing database):
-- ALTER TABLE attendance_logs ADD COLUMN IF NOT EXISTS meal TEXT DEFAULT '-';
-- ALTER TABLE subjects RENAME TO classes;
-- ALTER TABLE classes RENAME COLUMN subject_id TO class_id;
-- ALTER TABLE classes RENAME COLUMN subject_code TO class_code;
-- ALTER TABLE classes DROP COLUMN IF EXISTS section;
-- ALTER TABLE subject_students RENAME TO class_students;
-- ALTER TABLE class_students RENAME COLUMN subject_id TO class_id;
-- ALTER TABLE attendance_logs RENAME COLUMN subject_id TO class_id;
```

</details>

### Quick Start in VS Code

1. **Configure Supabase Credentials**:
   Open `.streamlit/secrets.toml` and fill in your Supabase project details:
   ```toml
   supabase_url = "https://your-project.supabase.co"
   supabase_key = "your-anon-key"
   ```

2. **Run the App**:
   - In VS Code: Press **F5** (or run `streamlit run app.py` with `.venv` active)
   - Or run the batch script: `.\run.bat`

The app will open at `http://localhost:8501` 🎉

---

## ☁️ Deployment

### Hugging Face Spaces (Recommended — Free, 16GB RAM)

1. Create a new Space at [huggingface.co/new-space](https://huggingface.co/new-space)
2. Select **Streamlit** as the SDK
3. Connect your GitHub repo
4. Add secrets in Space Settings:
   - `supabase_url` → your Supabase URL
   - `supabase_key` → your Supabase anon key
5. Done! 🚀

### Streamlit Community Cloud (Free, 1GB RAM)

1. Go to [share.streamlit.io](https://share.streamlit.io)
2. Connect your GitHub repo
3. Set `app.py` as the main file
4. Add secrets in the app settings dashboard
5. Deploy!

---

## 🔐 How It Works

### Face Recognition Flow
```
Upload Photo → Detect Faces (dlib) → Extract 128D Embeddings
    → SVM Classifier → Match with enrolled students → Mark attendance
```

### Hand Gesture Meal Recognition Flow
```
Detect Raised Hands (MediaPipe Gesture Recognizer)
    → Classify Hand State: Open Palm (🖐🏻) or Closed Fist (✊🏻)
    → Map Hand to Nearest Student Face
    → Determine Meal:
        • 1 Hand Open (Left or Right)               → 🖐🏻 (Lunch)
        • 1 Hand Closed (Left or Right)             → ✊🏻 (Snacks)
        • Both Hands Raised (One Open + One Closed) → 🖐🏻✊🏻 (Both Lunch & Snacks)
        • No Hand Raised / Absent                   → - (None)
    → Record in attendance log & export to Excel
```

### Voice Recognition Flow
```
Record Audio → Split into segments (Librosa) → Extract voice embeddings (Resemblyzer)
    → Cosine similarity matching → Identify speakers → Mark attendance
```

### Student Login Flow
```
Capture Face → Extract embedding → Predict identity (SVM)
    → Verify distance ≤ 0.6 → Login successful
```

---

<p align="center">
  <strong>Lectra Personal Workspace</strong>
</p>

