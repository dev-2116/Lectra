<p align="center">
  <img src="logo.png" width="220" alt="Lectra Logo"/>
</p>

<h1 align="center">Lectra — AI-Powered Attendance System</h1>

<p align="center">
  <strong>Lectra (Lecture + Technology)</strong> — Take attendance in seconds using Face Recognition powered by AI.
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

Lectra (**Lecture + Technology**) is an **AI-powered attendance management system** built for teachers and students. Instead of manual roll calls, teachers can simply **upload a class photo** — and Lectra's AI will automatically identify who's present.

- 📸 **Snap a photo** → AI detects faces → Attendance marked
- 🔗 **Share a QR code** → Students join your class instantly

---

## ✨ Features

### 👨‍🏫 Teacher Portal
| Feature | Description |
|---------|-------------|
| **Dedicated Auth** | Clean, secure teacher sign-in and account registration |
| **Class Management** | Create and organize classes with unique class codes |
| **In-Class Student Registration** | Register students directly inside each class with student name, class-unique roll number, and clear face photo |
| **Face-Based Attendance** | Upload or capture class group photos — AI scopes identification strictly to enrolled students in the class |
| **Excel Export (.xlsx)** | Download clean, formatted attendance sheets with Roll Number, Name, Mark (P/A), and Status |
| **Attendance History** | View full session records with real-time statistics |

---

## 🛠 Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend** | [Streamlit](https://streamlit.io) — Python-based interactive web UI |
| **Database** | [Supabase](https://supabase.com) — PostgreSQL with real-time APIs |
| **Face Recognition** | [dlib](http://dlib.net/) + SVM Classifier + Euclidean Distance (multi-scale upsampling) |
| **Auth** | [bcrypt](https://github.com/pyca/bcrypt) — secure password hashing for teachers |
| **Data Export** | [OpenPyXL](https://openpyxl.readthedocs.io/) — styled Excel (.xlsx) attendance reports |

---

## 🏗 Architecture

```
lectra/
├── app.py                          # Dedicated Teacher Portal entry point
├── requirements.txt                # Python dependencies
├── .gitignore
│
├── src/
│   ├── screens/                    # Page-level screens
│   │   ├── teacher.py              # Teacher auth, dashboard, student roster & attendance
│   │   └── home_screen.py          # Portal redirection
│   │
│   ├── components/                 # Reusable UI components
│   │   ├── header.py               # App header/logo
│   │   ├── footer.py               # App footer
│   │   ├── class_card.py           # Class display card
│   │   ├── attendance_result.py    # Attendance results table + confirm/discard
│   │   ├── add_photos.py           # Photo upload/capture dialog
│   │   ├── dialogue_create_class.py
│   │   └── dialogue_share_class.py
│   │
│   ├── pipelines/                  # AI/ML pipelines
│   │   └── face_pipeline.py        # Multi-scale face detection, embedding & class-scoped SVM
│   │
│   ├── database/                   # Database layer
│   │   ├── config.py               # Supabase client initialization
│   │   └── db.py                   # Enrolled student registration, roll number check & CRUD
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

-- 🔄 Roll number migration for existing databases:
ALTER TABLE class_students ADD COLUMN IF NOT EXISTS roll_no TEXT;
ALTER TABLE students ADD COLUMN IF NOT EXISTS roll_no TEXT;
```

</details>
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

-- 🔄 Optional Migration (if upgrading an existing database from subjects):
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

### Student Login Flow
```
Capture Face → Extract embedding → Predict identity (SVM)
    → Verify distance ≤ 0.6 → Login successful
```

---

<p align="center">
  <strong>Lectra Personal Workspace</strong>
</p>

