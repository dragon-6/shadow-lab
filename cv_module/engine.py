import os
import base64
from binascii import Error as Base64Error
import threading
import cv2
import numpy as np
from cv_module.scoring import normalize_mask, score_masks
from cv_module.topics import BASE_DIR, load_template

MODEL_PATH = os.path.join(BASE_DIR, "models", "hand_landmarker.task")
LOW_IOU = 0.3
FULL_IOU = {1: 0.65, 2: 0.65, 3: 0.65, 4: 0.5, 5: 0.65}
lock = threading.Lock()
pre = None


def get_pre():
    global pre
    if pre is None:
        from cv_module.preprocessor import Preprocessor

        pre = Preprocessor(MODEL_PATH)
    return pre


def close_detector():
    global pre
    with lock:
        if pre is not None:
            pre.landmarker.close()
            pre = None


def decode_image(base64_str):
    if not isinstance(base64_str, str) or not base64_str:
        return None
    text = base64_str.split(",", 1)[-1]
    try:
        raw = base64.b64decode(text, validate=True)
        if raw:
            return cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    except (Base64Error, ValueError, cv2.error):
        return None
    return None


def to_points(iou, topic_id):
    full = FULL_IOU.get(topic_id, 0.65)
    value = 5 * (iou - LOW_IOU) / (full - LOW_IOU)
    value = max(0.0, min(5.0, value))
    return round(value, 1)


def comparison_image(template, hand):
    template_pixels = template > 127
    hand_pixels = hand > 127
    image = np.zeros((*template.shape, 3), dtype=np.uint8)
    image[template_pixels] = (245, 160, 60)
    image[hand_pixels] = (60, 165, 255)
    image[template_pixels & hand_pixels] = (107, 210, 80)
    ok, png = cv2.imencode(".png", image)
    if ok:
        return "data:image/png;base64," + base64.b64encode(png.tobytes()).decode("ascii")
    return None


def score_frame(base64_str, topic_id, *, include_comparison=False):
    result = {
        "status": "ok",
        "score": None,
        "iou": None,
        "coverage": None,
        "outside_ratio": None,
        "mask": None,
    }
    template = load_template(topic_id)
    template = normalize_mask(template) if template is not None else None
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
    hand = normalize_mask(mask)
    if hand is None:
        result["status"] = "invalid_mask"
        return result
    info = score_masks(template, hand)
    if info is None:
        result["status"] = "invalid_mask"
        return result
    iou = info["score"] / 100
    result["iou"] = round(iou, 3)
    result["score"] = to_points(iou, topic_id)
    result["coverage"] = info["coverage"]
    result["outside_ratio"] = info["outside_ratio"]
    result["mask"] = mask
    if include_comparison:
        result["comparisonImageBase64"] = comparison_image(template, hand)
    return result
