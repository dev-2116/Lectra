import numpy as np
import dlib
import face_recognition_models
from sklearn.svm import SVC
import streamlit as st
from src.database.db import get_all_students

@st.cache_resource
def load_dlib_models():
    detector = dlib.get_frontal_face_detector()

    sp = dlib.shape_predictor(
        face_recognition_models.pose_predictor_model_location()
    )

    facerec = dlib.face_recognition_model_v1(
        face_recognition_models.face_recognition_model_location()
    )

    return detector, sp, facerec

def get_face_embeddings(image_np, return_boxes=False):
    detector, sp, facerec = load_dlib_models()
    
    # 1. Primary detection with standard upsampling
    faces = detector(image_np, 1)

    # 2. Fallback to upsampling=0 for high-resolution photos or close-ups
    if len(faces) == 0:
        faces = detector(image_np, 0)

    # 3. Fallback to upsampling=2 for distant or small faces in group photos
    if len(faces) == 0 and min(image_np.shape[:2]) <= 1200:
        faces = detector(image_np, 2)

    encodings = []
    face_boxes = []

    for face in faces:
        shape = sp(image_np, face)
        face_descriptor = facerec.compute_face_descriptor(
            image_np, shape, 1
        )
        encodings.append(np.array(face_descriptor))
        face_boxes.append((face.left(), face.top(), face.right(), face.bottom()))

    if return_boxes:
        return encodings, face_boxes
    return encodings

@st.cache_resource
def get_trained_model():
    students = get_all_students()
    X, y = [], []

    for student in students:
        encodings = student.get("face_embedding")
        if encodings is not None:
            encoding = np.array(encodings).flatten()
            if len(encoding) >= 128:
                X.append(encoding[:128])
                y.append(student.get("student_id"))

    if not X:
        return None

    X, y = np.array(X), np.array(y)
    unique_classes = len(set(y))

    # 1-Student Fix Bypass
    if unique_classes == 1:
        return {'clf': None, 'x': X, 'y': y}

    model = SVC(
        kernel='linear',
        probability=True,
        class_weight='balanced'
    )

    try:
        model.fit(X, y)
    except Exception as e:
        st.error(f"Training Error: {e}")
        return None

    return {'clf': model, 'x': X, 'y': y}

def train_classifier():
    get_trained_model.clear()  # Only clear classifier cache, not dlib models
    return bool(get_trained_model())

def predict_attendance(image_np, candidate_student_ids=None):
    """
    Detects enrolled student faces in the classroom photo.
    Optionally scopes recognition to candidate_student_ids (students of the active class).
    Returns:
    - detected_students: dict of {student_id: True}
    - all_students: list of candidate student IDs
    - face_count: total faces detected in photo
    """
    detected_students = {}

    if image_np is None:
        return detected_students, [], 0

    encodings = get_face_embeddings(image_np, return_boxes=False)
    model_data = get_trained_model()

    # If cache is missing or empty, refresh from database
    if not model_data or model_data.get('x') is None or len(model_data['x']) == 0:
        train_classifier()
        model_data = get_trained_model()

    if not model_data or model_data.get('x') is None or len(model_data['x']) == 0:
        return detected_students, [], len(encodings)

    X_train = model_data['x']
    y_train = model_data['y']

    # Filter to candidate students if specified
    if candidate_student_ids is not None:
        candidate_set = set(str(cid).strip() for cid in candidate_student_ids if cid is not None)
        filtered_X, filtered_y = [], []
        for x_vec, y_id in zip(X_train, y_train):
            if str(y_id).strip() in candidate_set:
                filtered_X.append(x_vec)
                filtered_y.append(y_id)
        if filtered_X:
            X_train = np.array(filtered_X)
            y_train = np.array(filtered_y)

    all_students = sorted(list(set(y_train)))

    # Robust minimum Euclidean distance matching for real-world face recognition
    for encoding in encodings:
        best_student_id = None
        min_distance = float('inf')

        for s_emb, s_id in zip(X_train, y_train):
            dist = float(np.linalg.norm(s_emb - encoding))
            if dist < min_distance:
                min_distance = dist
                best_student_id = int(s_id) if str(s_id).isdigit() else str(s_id)

        # Standard face recognition matching threshold for real-world webcams/photos (0.65)
        if best_student_id is not None and min_distance <= 0.65:
            detected_students[best_student_id] = True

    return detected_students, all_students, len(encodings)
