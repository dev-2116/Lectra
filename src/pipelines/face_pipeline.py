"""
Lectra Face Recognition Pipeline — InsightFace (SCRFD detection + ArcFace recognition).

- SCRFD (det_10g) face detection with overlapping image tiling for small/distant faces.
- ArcFace (w600k_r50) 512D embeddings, matched by cosine similarity against a
  per-student centroid built from all enrollment photos.
- Face quality checks (detection score, minimum size, blur, brightness).
- Multi-photo session analysis with aggregation and duplicate prevention.
- Three-tier matching: CONFIDENT -> auto Present, REVIEW -> manual verification
  queue, below REVIEW -> unmatched. Accuracy is prioritized over coverage.

Legacy dlib 128D embeddings stored by older versions are detected, excluded
from matching, and flagged for re-enrollment (see parse_embedding_payload).
"""

import numpy as np
import cv2
import streamlit as st

from insightface.app import FaceAnalysis
from insightface.utils import face_align

# ==================== CONFIGURATION ====================

# Matching thresholds (cosine similarity on L2-normalized embeddings).
# Deliberately conservative: accuracy over automatic coverage.
CONFIDENT_SIMILARITY = 0.45       # >= : auto-mark Present
REVIEW_SIMILARITY = 0.32          # >= : send to manual verification queue
# < REVIEW_SIMILARITY             -> unmatched face

# Detection / quality settings
DET_THRESH = 0.5                  # SCRFD detection confidence
DET_SIZE = (640, 640)             # full-image detection input size
MIN_FACE_SIZE = 36                # smallest face side (px, original scale) accepted
BLUR_MIN = 10.0                   # min Laplacian variance of aligned crop (sharpness)
BRIGHTNESS_RANGE = (15, 240)      # acceptable mean brightness of aligned crop
BLUR_CHECK_MIN_SIZE = 64          # only blur-check faces at least this large

# Tiling (for small/distant faces in large classroom photos)
TILE_TRIGGER_MIN_SIDE = 1280      # trigger on max(w, h) >= this (e.g. 1920x1080)
TILE_TRIGGER_MAX_FACES = 12       # tile if fewer faces than this were found
TILE_TRIGGER_MIN_FACE = 96        # or if the largest face is smaller than this
TILE_SIZE = 960                   # tile edge (px)
TILE_STRIDE_RATIO = 0.75          # stride = TILE_SIZE * ratio (25% overlap)
TILE_DET_SIZE = (640, 640)        # per-tile detection size (effective zoom)
NMS_IOU = 0.4                     # IoU threshold for merging tile detections
MAX_FACES_PER_IMAGE = 200         # safety cap after NMS

CROP_DISPLAY_SIZE = 160           # review-queue crop size for the UI


# ==================== MODEL LOADING ====================

@st.cache_resource(show_spinner=False)
def load_face_engine():
    """Loads the InsightFace SCRFD detector + ArcFace recognizer (CPU)."""
    try:
        app = FaceAnalysis(
            name=MODEL_NAME,
            allowed_modules=["detection", "recognition"],
            providers=["CPUExecutionProvider"],
        )
        app.prepare(ctx_id=-1, det_size=DET_SIZE, det_thresh=DET_THRESH)
        return app
    except Exception as e:
        st.error(
            "Failed to load the face recognition models. On first run the "
            f"'{MODEL_NAME}' model pack is downloaded automatically (~330 MB, "
            f"needs internet). Error: {e}"
        )
        return None


# ==================== IMAGE HELPERS ====================

def to_bgr(image_rgb):
    """RGB uint8 ndarray -> BGR ndarray (InsightFace/OpenCV convention)."""
    if image_rgb is None:
        return None
    img = np.asarray(image_rgb)
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.ndim == 3 and img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)
    elif img.ndim == 3 and img.shape[2] == 3:
        img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    return np.ascontiguousarray(img)


def _l2_normalize(vec):
    vec = np.asarray(vec, dtype=np.float32).ravel()
    norm = float(np.linalg.norm(vec))
    if norm <= 0:
        return vec
    return vec / norm


def _clamp_box(bbox, w, h, margin=0.0):
    x1, y1, x2, y2 = [float(v) for v in bbox[:4]]
    if margin > 0:
        mx = (x2 - x1) * margin
        my = (y2 - y1) * margin
        x1, y1, x2, y2 = x1 - mx, y1 - my, x2 + mx, y2 + my
    x1 = int(max(0, min(w - 1, x1)))
    y1 = int(max(0, min(h - 1, y1)))
    x2 = int(max(1, min(w, x2)))
    y2 = int(max(1, min(h, y2)))
    return x1, y1, x2, y2


def extract_face_crop(image_bgr, bbox, size=CROP_DISPLAY_SIZE):
    """Crops a face region (with margin) and resizes it for UI display."""
    if image_bgr is None:
        return None
    h, w = image_bgr.shape[:2]
    x1, y1, x2, y2 = _clamp_box(bbox, w, h, margin=0.28)
    crop = image_bgr[y1:y2, x1:x2]
    if crop.size == 0:
        return None
    return cv2.resize(crop, (size, int(size * (y2 - y1) / max(1, (x2 - x1)))))


# ==================== DETECTION ====================

def _detect_raw(image_bgr, det_size):
    """Runs SCRFD on an image; returns list of detection dicts."""
    app = load_face_engine()
    if app is None or image_bgr is None:
        return []
    try:
        faces = app.get(image_bgr)
    except Exception as e:
        print(f"Detection error: {e}")
        return []

    detections = []
    for f in faces:
        kps = getattr(f, "kps", None)
        if kps is None:
            continue
        detections.append({
            "bbox": np.array(f.bbox[:4], dtype=np.float32),
            "kps": np.array(kps, dtype=np.float32),
            "score": float(getattr(f, "det_score", 1.0)),
        })
    return detections


def _tile_starts(total, tile, stride):
    if total <= tile:
        return [0]
    starts = list(range(0, max(total - tile, 0) + 1, stride))
    if starts[-1] != max(total - tile, 0):
        starts.append(max(total - tile, 0))
    return starts


def _nms_merge(detections, iou_thr=NMS_IOU):
    """Greedy IoU-based NMS over detection dicts from overlapping tiles."""
    if not detections:
        return []
    boxes = np.array([d["bbox"] for d in detections], dtype=np.float32)
    scores = np.array([d["score"] for d in detections], dtype=np.float32)
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = np.maximum(0, x2 - x1) * np.maximum(0, y2 - y1)

    order = scores.argsort()[::-1]
    keep = []
    while order.size > 0:
        i = order[0]
        keep.append(int(i))
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        w = np.maximum(0.0, xx2 - xx1)
        h = np.maximum(0.0, yy2 - yy1)
        inter = w * h
        union = areas[i] + areas[order[1:]] - inter
        iou = np.where(union > 0, inter / union, 0.0)
        order = order[1:][iou <= iou_thr]

    return [detections[i] for i in keep]


def detect_faces(image_bgr, enable_tiling=True):
    """
    Detects all faces in the image. For large classroom photos where faces are
    small or few faces were found, runs an overlapping-tile second pass and
    merges results (NMS) so distant faces are not missed.
    Returns list of detection dicts {bbox, kps, score, source}.
    """
    if image_bgr is None:
        return []
    h, w = image_bgr.shape[:2]

    full = _detect_raw(image_bgr, DET_SIZE)
    for d in full:
        d["source"] = "full"

    should_tile = (
        enable_tiling
        and max(h, w) >= TILE_TRIGGER_MIN_SIDE
        and (
            len(full) < TILE_TRIGGER_MAX_FACES
            or (len(full) > 0 and max(
                (d["bbox"][2] - d["bbox"][0]) for d in full) < TILE_TRIGGER_MIN_FACE)
        )
    )

    if should_tile:
        stride = int(TILE_SIZE * TILE_STRIDE_RATIO)
        detections = list(full)
        for y0 in _tile_starts(h, TILE_SIZE, stride):
            for x0 in _tile_starts(w, TILE_SIZE, stride):
                tile = image_bgr[y0:y0 + TILE_SIZE, x0:x0 + TILE_SIZE]
                if tile.shape[0] < 80 or tile.shape[1] < 80:
                    continue
                for d in _detect_raw(np.ascontiguousarray(tile), TILE_DET_SIZE):
                    bbox = d["bbox"].copy()
                    bbox[0] += x0; bbox[2] += x0
                    bbox[1] += y0; bbox[3] += y0
                    d["bbox"] = bbox
                    d["kps"] = d["kps"] + np.array([x0, y0], dtype=np.float32)
                    d["source"] = "tile"
                    detections.append(d)
        merged = _nms_merge(detections)
        if len(merged) > MAX_FACES_PER_IMAGE:
            merged.sort(key=lambda d: d["score"], reverse=True)
            merged = merged[:MAX_FACES_PER_IMAGE]
        return merged

    return full[:MAX_FACES_PER_IMAGE]


# ==================== QUALITY CHECKS ====================

def quality_check(image_bgr, det):
    """Returns (passed: bool, reason: str). Rejects low-quality faces."""
    h, w = image_bgr.shape[:2]
    x1, y1, x2, y2 = _clamp_box(det["bbox"], w, h)
    face_w, face_h = x2 - x1, y2 - y1

    if det["score"] < DET_THRESH:
        return False, "low detection confidence"
    if min(face_w, face_h) < MIN_FACE_SIZE:
        return False, "face too small"

    if min(face_w, face_h) >= BLUR_CHECK_MIN_SIZE:
        try:
            aligned = face_align.norm_crop(image_bgr, det["kps"])
            gray = cv2.cvtColor(aligned, cv2.COLOR_BGR2GRAY)
            blur = cv2.Laplacian(gray, cv2.CV_64F).var()
            if blur < BLUR_MIN:
                return False, "blurry face"
            bright = float(gray.mean())
            if bright < BRIGHTNESS_RANGE[0] or bright > BRIGHTNESS_RANGE[1]:
                return False, "poor lighting"
        except Exception:
            pass  # quality pipeline must never block recognition entirely
    return True, ""


# ==================== EMBEDDINGS ====================

def compute_embedding(image_bgr, kps):
    """Computes a 512D L2-normalized ArcFace embedding from landmarks.

    Uses face_align.norm_crop + the recognizer's get_feat directly so it works
    with bare landmark arrays (no Face object needed, e.g. for tile-merged
    detections)."""
    app = load_face_engine()
    if app is None or kps is None:
        return None
    try:
        rec = app.models.get("recognition")
        if rec is None:
            return None
        aligned = face_align.norm_crop(image_bgr, landmark=kps, image_size=112)
        feat = rec.get_feat(aligned).flatten()
        if feat is None or feat.shape[0] != EMBED_DIM:
            return None
        return _l2_normalize(feat)
    except Exception as e:
        print(f"Embedding error: {e}")
        return None


def extract_enrollment_embeddings(images_rgb):
    """
    Enrollment: extracts one embedding per photo (best-quality face found).
    Returns (embeddings: list[np.ndarray], per_photo_status: list[dict]).
    """
    embeddings, statuses = [], []
    for idx, img in enumerate(images_rgb):
        bgr = to_bgr(img)
        if bgr is None:
            statuses.append({"photo": idx + 1, "ok": False, "reason": "unreadable image"})
            continue
        dets = detect_faces(bgr, enable_tiling=False)
        if not dets:
            statuses.append({"photo": idx + 1, "ok": False, "reason": "no face detected"})
            continue

        best = None
        for d in dets:
            ok, _ = quality_check(bgr, d)
            if ok:
                area = (d["bbox"][2] - d["bbox"][0]) * (d["bbox"][3] - d["bbox"][1])
                if best is None or area > best[0]:
                    best = (area, d)
        if best is None:
            statuses.append({"photo": idx + 1, "ok": False,
                             "reason": "faces found but none passed quality checks"})
            continue

        emb = compute_embedding(bgr, best[1]["kps"])
        if emb is None:
            statuses.append({"photo": idx + 1, "ok": False, "reason": "embedding failed"})
            continue

        embeddings.append(emb)
        statuses.append({"photo": idx + 1, "ok": True, "faces_in_photo": len(dets)})

    return embeddings, statuses


# ==================== EMBEDDING STORAGE FORMAT (JSONB) ====================
# Storage helpers live in src/utils/embedding_format.py (no heavy ML imports)
# so the database layer can validate payloads without loading InsightFace.

from src.utils.embedding_format import (  # noqa: E402  (re-exported for callers)
    MODEL_NAME,
    EMBED_DIM,
    build_embedding_payload,
    parse_embedding_payload,
    is_legacy_embedding,
)


# ==================== MATCHING ====================

def _student_centroids(candidate_students):
    """Builds a per-student centroid embedding from all enrollment photos."""
    centroids = {}
    for s in candidate_students:
        embs = parse_embedding_payload(s.get("face_embedding"))
        if not embs:
            continue
        centroid = _l2_normalize(np.mean(np.stack(embs, axis=0), axis=0))
        centroids[s["student_id"]] = centroid
    return centroids


def _match_face(embedding, centroids):
    """Returns (best_student_id, best_similarity) for one face embedding."""
    best_id, best_sim = None, -1.0
    for sid, centroid in centroids.items():
        sim = float(np.dot(embedding, centroid))
        if sim > best_sim:
            best_sim, best_id = sim, sid
    return best_id, best_sim


# ==================== SESSION ANALYSIS (MULTI-PHOTO) ====================

def run_session_analysis(images_rgb, candidate_students, progress_cb=None):
    """
    Analyzes 1-5 classroom photographs for one attendance session.

    Aggregates recognition across all photos and prevents duplicates: each
    enrolled student appears at most once in 'present' or 'review'.

    Returns a session result dict:
    {
      'photos_processed': int,
      'faces_detected': int,            # quality-passed detections
      'faces_total_raw': int,           # before quality filtering
      'present': {student_id: {'similarity', 'photo', 'bbox'}},
      'review': [ {student_id, similarity, photo, bbox, crop} ],  # manual queue
      'unknown_faces': [ {photo, bbox, crop} ],                   # not matched
      'rejected': [ {photo, reason} ],
      'errors': [str],
      'legacy_students': [...],
    }
    """
    result = {
        "photos_processed": 0,
        "faces_detected": 0,
        "faces_total_raw": 0,
        "present": {},
        "review": [],
        "unknown_faces": [],
        "rejected": [],
        "errors": [],
        "legacy_students": [],
    }
    bgr_images = []
    for idx, img in enumerate(images_rgb):
        bgr = to_bgr(img)
        if bgr is None:
            result["errors"].append(f"Photo {idx + 1}: could not be read")
        else:
            bgr_images.append((idx, bgr))

    if not bgr_images:
        return result

    centroids = _student_centroids(candidate_students)
    result["legacy_students"] = [
        s for s in candidate_students
        if s.get("face_embedding") is not None and s["student_id"] not in centroids
    ]

    # Accumulator: student_id -> list of matches across photos
    student_matches = {}

    total_photos = len(bgr_images)
    for order, (idx, bgr) in enumerate(bgr_images):
        if progress_cb is not None:
            progress_cb(order, total_photos, idx)

        dets = detect_faces(bgr)
        result["faces_total_raw"] += len(dets)

        kept = 0
        for det in dets:
            ok, reason = quality_check(bgr, det)
            if not ok:
                result["rejected"].append({"photo": idx + 1, "reason": reason})
                continue
            kept += 1

            emb = compute_embedding(bgr, det["kps"])
            if emb is None:
                result["errors"].append(f"Photo {idx + 1}: embedding failed for a face")
                continue

            sid, sim = _match_face(emb, centroids)
            entry = {
                "student_id": sid,
                "similarity": round(float(sim), 4),
                "photo": idx + 1,
                "bbox": det["bbox"].tolist(),
                "crop": extract_face_crop(bgr, det["bbox"]),
            }

            if sid is not None and sim >= CONFIDENT_SIMILARITY:
                student_matches.setdefault(sid, []).append({**entry, "tier": "confident"})
            elif sid is not None and sim >= REVIEW_SIMILARITY:
                student_matches.setdefault(sid, []).append({**entry, "tier": "review"})
            else:
                # Unmatched face (unenrolled person or below-review similarity)
                if len(result["unknown_faces"]) < 24:
                    result["unknown_faces"].append(
                        {"photo": idx + 1, "bbox": det["bbox"].tolist(), "crop": entry["crop"]})

        result["faces_detected"] += kept
        result["photos_processed"] += 1

    if progress_cb is not None:
        progress_cb(total_photos, total_photos, None)

    # Aggregate across photos — one verdict per student (duplicate prevention)
    for sid, matches in student_matches.items():
        confident = [m for m in matches if m["tier"] == "confident"]
        pool = confident if confident else matches
        best = max(pool, key=lambda m: m["similarity"])
        if confident:
            result["present"][sid] = {
                "similarity": best["similarity"],
                "photo": best["photo"],
                "bbox": best["bbox"],
            }
        else:
            result["review"].append({
                "student_id": sid,
                "similarity": best["similarity"],
                "photo": best["photo"],
                "bbox": best["bbox"],
                "crop": best["crop"],
            })

    result["review"].sort(key=lambda m: m["similarity"], reverse=True)
    return result


def refresh_models():
    """No-op hook: centroids are rebuilt from the database on every session."""
    return True
