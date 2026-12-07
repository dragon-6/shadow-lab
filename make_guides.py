import os
import cv2
import numpy as np

names = ["bird", "cat", "cow", "dolphin", "rabbit"]
os.makedirs("out/guides", exist_ok=True)

for name in names:
    t = cv2.imread("templates/" + name + ".png", cv2.IMREAD_GRAYSCALE)
    _, t = cv2.threshold(t, 127, 255, cv2.THRESH_BINARY)
    contours, _ = cv2.findContours(t, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    guide = np.zeros((240, 320, 4), np.uint8)
    cv2.drawContours(guide, contours, -1, (0, 0, 0, 255), 2, cv2.LINE_AA)
    cv2.imwrite("out/guides/" + name + ".png", guide)
    print("저장:", name)