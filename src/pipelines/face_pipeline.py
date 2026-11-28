import numpy as np
import dlib
import face_recognition_models
from sklearn.svm import SVC
import streamlit as st
from src.database.db import get_all_students
from src.pipelines.hand_pipeline import detect_raised_hands, assign_hands_to_students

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
    faces = detector(image_np, 1)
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

def predict_attendance_and_meals(image_np):
    """
    Detects enrolled student faces AND their raised hand gestures (Lunch/Snacks/Both).
    Returns:
    - detected_students: dict of {student_id: True}
    - student_meals: dict of {student_id: '🖐🏻' | '✊🏻' | '🖐🏻✊🏻' | '-'}
    - face_count: int
    """
    detected_students = {}
    student_meals = {}

    if image_np is None:
        return detected_students, student_meals, 0

    encodings, face_boxes = get_face_embeddings(image_np, return_boxes=True)
    model_data = get_trained_model()

    if not model_data:
        return detected_students, student_meals, len(encodings)

    clf = model_data['clf']
    X_train = model_data['x']
    y_train = model_data['y']

    all_students = sorted(list(set(y_train)))
    student_locations = {}

    for encoding, box in zip(encodings, face_boxes):
        if clf is None:
            predicted_id = int(all_students[0])
        else:
            predicted_id = int(clf.predict([encoding])[0])

        try:
            idx = list(y_train).index(predicted_id)
            student_embedding = X_train[idx]
            distance = np.linalg.norm(student_embedding - encoding)

            if distance <= 0.6:
                detected_students[predicted_id] = True
                student_locations[predicted_id] = box
        except (ValueError, IndexError):
            continue

    # Detect raised hands and evaluate meals for detected present students
    try:
        detected_hands = detect_raised_hands(image_np)
        student_meals = assign_hands_to_students(student_locations, detected_hands, image_np.shape)
    except Exception as e:
        print(f"Meal detection notice: {e}")
        student_meals = {sid: '-' for sid in detected_students}

    return detected_students, student_meals, len(encodings)

def predict_attendance(image_np):
    detected_students, _, count = predict_attendance_and_meals(image_np)
    model_data = get_trained_model()
    all_students = sorted(list(set(model_data['y']))) if model_data else []
    return detected_students, all_students, count
