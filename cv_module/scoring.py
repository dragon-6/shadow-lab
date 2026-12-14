import cv2
import numpy as np


def normalize_mask(mask, size=192, margin=8):
    """Center a silhouette and scale it uniformly while preserving its orientation."""
    binary = (mask > 127).astype(np.uint8) * 255
    x, y, width, height = cv2.boundingRect(binary)
    if not width or not height:
        return None

    scale = (size - 2 * margin) / max(width, height)
    scaled_width = max(1, round(width * scale))
    scaled_height = max(1, round(height * scale))
    crop = binary[y:y + height, x:x + width]
    scaled = cv2.resize(crop, (scaled_width, scaled_height), interpolation=cv2.INTER_NEAREST)
    canvas = np.zeros((size, size), dtype=np.uint8)
    left = (size - scaled_width) // 2
    top = (size - scaled_height) // 2
    canvas[top:top + scaled_height, left:left + scaled_width] = scaled
    return canvas


def score_masks(template, hand):
    t = template > 127
    h = hand > 127
    if t.shape != h.shape:
        return None
    t_area = int(t.sum())
    h_area = int(h.sum())
    if t_area == 0 or h_area == 0:
        return None
    inter = int(np.logical_and(t, h).sum())
    union = int(np.logical_or(t, h).sum())
    coverage = inter / t_area
    outside = 1 - inter / h_area
    return {
        "score": round(100 * inter / union, 1),
        "coverage": round(coverage, 3),
        "outside_ratio": round(outside, 3),
    }
