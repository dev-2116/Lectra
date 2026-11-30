# Lectra Upgrade Notes — Dlib/SVM → InsightFace (SCRFD + ArcFace)

Date: 2026-11-30

## 1. Face Recognition (complete replacement)

| | Old (removed) | New |
|---|---|---|
| Detection | dlib HOG frontal detector | **SCRFD** `det_10g` (InsightFace `buffalo_l`) |
| Embedding | dlib ResNet 128D | **ArcFace** `w600k_r50` — **512D**, L2-normalized |
| Matching | linear SVM + Euclidean distance ≤ 0.65 | **cosine similarity vs per-student centroid** |
| Group photos | single photo | **up to 5 photos/session**, aggregated |
| Small faces | upsampling 0/1/2 | **overlapping tiling** (25 % overlap) + NMS merge |

Matching tiers (`src/pipelines/face_pipeline.py`, tunable constants):

- similarity ≥ **0.45** → auto **Present**
- similarity ≥ **0.32** → **Manual Verification Queue** (face crop + similarity shown; teacher confirms)
- below → unmatched (listed, never marked)

Quality gates before recognition: SCRFD score ≥ 0.5, face ≥ 36 px, blur (Laplacian
variance) and brightness checks on the aligned crop. Duplicate prevention: one
verdict per student per session across all photos + per-student de-dup at insert.

## 2. UI/UX (redesigned, modeled on attend-ai-rfsx.vercel.app)

- Light slate palette (`#F8FAFC` bg, `#0F172A` text) + blue-600 `#155DFC` primary,
  Inter typography, rounded-2xl cards, soft shadows (`.streamlit/config.toml` theme updated to match).
- New reusable design system in `src/ui/base_layout.py` (`page_header`, `stat_card`,
  `pill`, `avatar_html`, `empty_state`, `table_header`, responsive rules).
- Every screen rebuilt: **Dashboard** (KPI cards + attendance-trend chart + quick actions),
  **Students** (KPIs, search, status pills, safe delete with confirmation),
  **Take Attendance** (multi-photo upload/camera, progress bar, verification queue,
  editable final P/A sheet), **Reports & History** (filters, rate chart, per-session
  view/export/delete), restyled auth screen and dialogs.
- All buttons/actions wired and verified (see §4).

## 3. Code audit changes

- **Removed dead code**: `src/screens/student_screen.py`, `src/screens/home_screen.py`,
  12 unused components (`subject_card`, `class_card`, `add_photos`, `attendance_result`,
  `auto_enroll`, `dialogue_*`, `footer`), unused `voice_embedding` param.
- **Removed dlib/SVM stack**: `dlib-bin`, `face_recognition_models`, `scikit-learn`
  out of `requirements.txt`; pipeline file fully rewritten; no dlib/sklearn imports remain.
- `src/database/db.py`: `update_student_face_embeddings()` added; `embedding_status`
  computed per student (`ok` / `legacy` / `missing` / `invalid`); duplicate-student
  rows dropped in `create_attendance()`.
- New `src/utils/embedding_format.py` — single source of truth for the JSONB
  embedding payload (no schema change needed; same `face_embedding` JSONB column).
- `requirements.txt` now: streamlit, numpy, pandas, openpyxl, pillow, insightface,
  onnxruntime, opencv-python-headless, supabase, bcrypt. `packages.txt` adds libglib2.0-1.
- README rewritten (old file had a broken/duplicated SQL section).

## 4. Verification performed (honest scope)

- `py_compile` + `pyflakes` clean on every file (fixed: missing `st` import,
  missing CSS import, markdown-in-HTML rendering issues, wrong icon font family,
  tiling trigger using `min` instead of `max` side, insightface 2.1 `get()` API change).
- **Pipeline end-to-end test** with the real model pack and ground-truth composites
  (scripts/test_face_pipeline.py): 6/6 enrollments, all 5 pasted students recognized
  (cosine 0.93–0.97), absent control student NOT marked, blurred face rejected by
  quality check in photo 1 and recovered from photo 2 (aggregation working), tiling
  merged full+tile detections without duplicates, legacy 128D payload excluded & flagged.
  ~10 s per 1920×1080 photo on CPU.
- **Streamlit AppTest**: auth, dashboard, students, attendance, history all render
  without exceptions; dialogs open; review-queue confirm button works.
- **Headless-browser screenshots**: auth, dashboard, students, attendance, reports —
  all render correctly (fonts, icons, uploader, cards).
- NOT yet verified (needs your environment): live Supabase reads/writes, real classroom
  photographs at 25–40 students, and camera input on a machine with a webcam.

## 5. Migration checklist for your deployment

1. `pip install -r requirements.txt` (dlib removed; insightface/onnxruntime added).
2. First run downloads `buffalo_l` (~330 MB) to `~/.insightface/models`.
3. **Re-enroll students with old 128D embeddings** — the Students page flags them
   "Re-enroll required". They are never matched until re-enrolled, so no wrong marks.
4. Enroll new students with **3–5 photos** each for best centroids.
5. No Supabase schema migration required.
