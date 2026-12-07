import cv2
import numpy as np
from cv_module.scoring import score_masks

template = cv2.imread("templates/2_rabbit.png", cv2.IMREAD_GRAYSCALE)
template = cv2.resize(template, (320, 240), interpolation=cv2.INTER_NEAREST)
_, template = cv2.threshold(template, 127, 255, cv2.THRESH_BINARY)

moments = cv2.moments(template, binaryImage=True)
cx = int(moments["m10"] / moments["m00"])
cy = int(moments["m01"] / moments["m00"])


def shift(mask, dx, dy):
    m = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(mask, m, (mask.shape[1], mask.shape[0]))


kernel = np.ones((15, 15), np.uint8)

small_circle = np.zeros_like(template)
cv2.circle(small_circle, (cx, cy), 15, 255, -1)

cases = [
    ("동일", template),
    ("5px 이동", shift(template, 5, 0)),
    ("20px 이동", shift(template, 20, 0)),
    ("100px 이동", shift(template, 100, 0)),
    ("작게 (침식)", cv2.erode(template, kernel)),
    ("크게 (팽창)", cv2.dilate(template, kernel)),
    ("작은 원 하나", small_circle),
    ("전체 흰색", np.full_like(template, 255)),
    ("빈 마스크", np.zeros_like(template)),
]

for name, hand in cases:
    print(name, score_masks(template, hand), sep="\t")