import os
import base64
import threading
import cv2
import numpy as np
from cv_module.preprocessor import Preprocessor
from cv_module.scoring import score_masks
from cv_module.topics import BASE_DIR, load_template

MODEL_PATH = os.path.join(BASE_DIR, "models", "hand_landmarker.task")
LOW_IOU = 0.3
FULL_IOU = {1: 0.65, 2: 0.65, 3: 0.65, 4: 0.5, 5: 0.65}
lock = threading.Lock()
pre = None


def get_pre():
    global pre
    if pre is None:
        pre = Preprocessor(MODEL_PATH)
    return pre


def decode_image(base64_str):
    if base64_str is None:
        return None
    text = base64_str
    if "," in text:
        text = text.split(",", 1)[1]
    try:
        raw = base64.b64decode(text)
    except Exception:
        return None
    arr = np.frombuffer(raw, np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def to_points(iou, topic_id):
    full = FULL_IOU.get(topic_id, 0.65)
    value = 5 * (iou - LOW_IOU) / (full - LOW_IOU)
    value = max(0.0, min(5.0, value))
    return round(value, 1)


def score_frame(base64_str, topic_id):
    result = {
        "status": "ok",
        "score": None,
        "iou": None,
        "coverage": None,
        "outside_ratio": None,
        "mask": None,
    }
    template = load_template(topic_id)
    if template is None:
        result["status"] = "invalid_topic"
        return result
    frame = decode_image(base64_str)
    if frame is None:
        result["status"] = "invalid_image"
        return result
    if frame.shape[1] != 320 or frame.shape[0] != 240:
        frame = cv2.resize(frame, (320, 240), interpolation=cv2.INTER_AREA)
    with lock:
        mask, status = get_pre().make_full_mask(frame)
    if mask is None:
        result["status"] = status
        return result
    info = score_masks(template, mask)
    if info is None:
        result["status"] = "invalid_mask"
        return result
    iou = info["score"] / 100
    result["iou"] = round(iou, 3)
    result["score"] = to_points(iou, topic_id)
    result["coverage"] = info["coverage"]
    result["outside_ratio"] = info["outside_ratio"]
    result["mask"] = mask
    return result