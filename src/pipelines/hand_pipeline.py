import os
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import streamlit as st

@st.cache_resource
def load_gesture_recognizer():
    model_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "models",
        "gesture_recognizer.task"
    )
    if not os.path.exists(model_path):
        model_path = os.path.join("models", "gesture_recognizer.task")
        
    base_options = python.BaseOptions(model_asset_path=model_path)
    options = vision.GestureRecognizerOptions(
        base_options=base_options,
        num_hands=20,  # Detect all students raising hands in class photo
        min_hand_detection_confidence=0.25,
        min_hand_presence_confidence=0.25
    )
    return vision.GestureRecognizer.create_from_options(options)

def _classify_hand_gesture(landmarks, category_name="None"):
    """
    Determines whether a hand is an Open Palm ('open') or Closed Fist ('closed').
    Uses both MediaPipe canned classification and geometric finger curl calculation.
    """
    if category_name in ["Open_Palm", "Victory", "Pointing_Up"]:
        canned_vote = "open"
    elif category_name == "Closed_Fist":
        canned_vote = "closed"
    else:
        canned_vote = None

    if not landmarks or len(landmarks) < 21:
        return canned_vote or "open"

    # Wrist landmark
    wrist = np.array([landmarks[0].x, landmarks[0].y, landmarks[0].z])

    # 4 Main Fingers: Index (8,6), Middle (12,10), Ring (16,14), Pinky (20,18)
    finger_tips = [8, 12, 16, 20]
    finger_pips = [6, 10, 14, 18]

    extended_count = 0
    for tip_idx, pip_idx in zip(finger_tips, finger_pips):
        tip = np.array([landmarks[tip_idx].x, landmarks[tip_idx].y, landmarks[tip_idx].z])
        pip = np.array([landmarks[pip_idx].x, landmarks[pip_idx].y, landmarks[pip_idx].z])
        d_tip = np.linalg.norm(tip - wrist)
        d_pip = np.linalg.norm(pip - wrist)
        if d_tip > d_pip * 1.05:
            extended_count += 1

    # Open Palm: 3 or 4 fingers extended
    if extended_count >= 3:
        return "open"
    # Closed Fist: 0 or 1 finger extended
    elif extended_count <= 1:
        return "closed"

    return canned_vote or ("open" if extended_count >= 2 else "closed")

def detect_raised_hands(image_np):
    """
    Detects all raised hands in a photo.
    Returns list of hand dicts:
    [{'cx': px_x, 'cy': px_y, 'gesture': 'open'|'closed', 'bbox': (x1, y1, x2, y2)}]
    """
    h, w = image_np.shape[:2]
    try:
        recognizer = load_gesture_recognizer()
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=image_np)
        result = recognizer.recognize(mp_image)
    except Exception as e:
        print(f"Error in hand gesture recognition: {e}")
        return []

    detected_hands = []
    if not result.hand_landmarks:
        return detected_hands

    for idx, landmarks in enumerate(result.hand_landmarks):
        category_name = "None"
        if result.gestures and idx < len(result.gestures) and result.gestures[idx]:
            category_name = result.gestures[idx][0].category_name

        gesture = _classify_hand_gesture(landmarks, category_name)

        # Calculate bounding box & center in pixel coords
        xs = [lm.x * w for lm in landmarks]
        ys = [lm.y * h for lm in landmarks]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        cx = (min_x + max_x) / 2
        cy = (min_y + max_y) / 2

        detected_hands.append({
            'cx': cx,
            'cy': cy,
            'gesture': gesture,
            'bbox': (min_x, min_y, max_x, max_y)
        })

    return detected_hands

def assign_hands_to_students(student_faces, detected_hands, image_shape):
    """
    Associates detected hands with the nearest student face.
    student_faces: dict of {student_id: (left, top, right, bottom)}
    detected_hands: list of {'cx', 'cy', 'gesture', ...}

    Returns:
    dict of {student_id: '🖐🏻' | '✊🏻' | '🖐🏻✊🏻' | '-'}
    """
    if not student_faces:
        return {}

    # Track list of gestures assigned to each student: {stu_id: [gesture1, gesture2]}
    student_gestures = {stu_id: [] for stu_id in student_faces}

    for hand in detected_hands:
        hx, hy = hand['cx'], hand['cy']
        best_stu = None
        min_dist = float('inf')

        for stu_id, bbox in student_faces.items():
            if isinstance(bbox, (list, tuple)) and len(bbox) == 1 and isinstance(bbox[0], (list, tuple)):
                bbox = bbox[0]
            left, top, right, bottom = bbox
            fx = (left + right) / 2
            fy = (top + bottom) / 2
            fw = right - left
            fh = bottom - top

            dx = abs(hx - fx)
            dy = hy - fy
            
            if dx <= max(fw * 3.5, 180) and dy <= max(fh * 4.0, 240):
                dist = np.sqrt(dx**2 + (max(0, dy) * 0.8)**2)
                if dist < min_dist:
                    min_dist = dist
                    best_stu = stu_id

        if best_stu is not None:
            if len(student_gestures[best_stu]) < 2:
                student_gestures[best_stu].append(hand['gesture'])

    # Evaluate meal choice for each student
    meal_map = {}
    for stu_id, gestures in student_gestures.items():
        if not gestures:
            meal_map[stu_id] = '-'
        elif len(gestures) == 1:
            meal_map[stu_id] = '🖐🏻' if gestures[0] == 'open' else '✊🏻'
        else:
            has_open = 'open' in gestures
            has_closed = 'closed' in gestures
            if has_open and has_closed:
                meal_map[stu_id] = '🖐🏻✊🏻'
            elif has_open:
                meal_map[stu_id] = '🖐🏻'
            else:
                meal_map[stu_id] = '✊🏻'

    return meal_map

# Aliases
detect_hands_and_gestures = detect_raised_hands
evaluate_student_meals = assign_hands_to_students
