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

def get_face_embeddings(image_np):
    detector, sp, facerec = load_dlib_models()
    faces = detector(image_np, 1)
    encodings = []

    for face in faces:
        shape = sp(image_np, face)
        face_descriptor = facerec.compute_face_descriptor(
            image_np, shape, 1
        )
        encodings.append(np.array(face_descriptor))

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

def predict_attendance(image_np):
    detected_students = {}

    if image_np is None:
        return detected_students, [], 0

    encodings = get_face_embeddings(image_np)
    model_data = get_trained_model()

    if not model_data:
        return detected_students, [], len(encodings)

    clf = model_data['clf']
    X_train = model_data['x']
    y_train = model_data['y']

    all_students = sorted(list(set(y_train)))

    for encoding in encodings:
        if clf is None:
            predicted_id = int(all_students[0])
        else:
            predicted_id = int(clf.predict([encoding])[0])

        idx = list(y_train).index(predicted_id)
        student_embedding = X_train[idx]

        distance = np.linalg.norm(student_embedding - encoding)

        if distance <= 0.6:
            detected_students[predicted_id] = True

    return detected_students, all_students, len(encodings)