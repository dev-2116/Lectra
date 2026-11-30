"""
Embedding storage format for Lectra (pure helpers, no heavy ML dependencies).

The `students.face_embedding` JSONB column stores either:
  - New format (InsightFace/ArcFace):
      {"model": "buffalo_l", "dim": 512, "updated_at": "...",
       "embeddings": [[512 floats], ...]}          # one entry per enrollment photo
  - Legacy format (removed dlib pipeline): a plain 128D list or list of 128D
    lists. Legacy data is never matched; students are flagged for re-enrollment.
"""

import numpy as np
from datetime import datetime

MODEL_NAME = "buffalo_l"
EMBED_DIM = 512


def build_embedding_payload(embeddings):
    """Wraps a list of 512D embeddings into the JSONB payload for storage."""
    return {
        "model": MODEL_NAME,
        "dim": EMBED_DIM,
        "updated_at": datetime.now().isoformat(),
        "embeddings": [np.asarray(e, dtype=np.float32).ravel().tolist() for e in embeddings],
    }


def _l2_normalize(vec):
    vec = np.asarray(vec, dtype=np.float32).ravel()
    norm = float(np.linalg.norm(vec))
    if norm <= 0:
        return vec
    return vec / norm


def parse_embedding_payload(payload):
    """
    Returns a list of 512D L2-normalized embeddings, or [] when the payload is
    missing, invalid, or a legacy dlib 128D payload (re-enrollment required).
    """
    if isinstance(payload, dict):
        embs = payload.get("embeddings")
        if payload.get("dim") != EMBED_DIM or not embs:
            return []
        out = []
        for e in embs:
            arr = np.asarray(e, dtype=np.float32).ravel()
            if arr.shape[0] == EMBED_DIM:
                out.append(_l2_normalize(arr))
        return out
    # Legacy formats: plain 128D list, or list of 128D lists — never matched
    return []


def is_legacy_embedding(payload):
    """True when the stored embedding comes from the removed dlib pipeline."""
    if payload is None:
        return False
    if isinstance(payload, dict):
        return payload.get("dim") != EMBED_DIM
    return isinstance(payload, (list, tuple)) and len(payload) > 0
