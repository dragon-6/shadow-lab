import numpy as np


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