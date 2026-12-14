import os
import sys
import cv2
import numpy as np
from cv_module.preprocessor import Preprocessor
from cv_module.scoring import score_masks

path = sys.argv[1]
name = sys.argv[2]

frame = cv2.imread(path)
if frame is None:
    print("사진을 못 읽음:", path)
    sys.exit()
frame = cv2.resize(frame, (320, 240), interpolation=cv2.INTER_AREA)

template = cv2.imread(os.path.join("templates", name + ".png"), cv2.IMREAD_GRAYSCALE)
if template is None:
    print("템플릿을 못 찾음:", name)
    sys.exit()
template = cv2.resize(template, (320, 240), interpolation=cv2.INTER_NEAREST)
_, template = cv2.threshold(template, 127, 255, cv2.THRESH_BINARY)

pre = Preprocessor()
mask, status = pre.make_full_mask(frame)
print("상태:", status)
if mask is None:
    sys.exit()

print(score_masks(template, mask))

view = frame.copy()
view[mask > 127] = (0, 0, 255)
view = cv2.addWeighted(view, 0.5, frame, 0.5, 0)
edge = cv2.morphologyEx(template, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
view[edge > 127] = (0, 255, 255)

zone = pre.last_zone
zone_edge = cv2.morphologyEx(zone, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
view[zone_edge > 127] = (0, 255, 0)
points = pre.find_points(frame)
for x, y in points:
    cv2.circle(view, (x, y), 2, (255, 0, 0), -1)

os.makedirs("out", exist_ok=True)
cv2.imwrite("out/full_mask.png", mask)
cv2.imwrite("out/full_view.png", cv2.resize(view, (640, 480), interpolation=cv2.INTER_NEAREST))
print("저장 완료: out/full_mask.png, out/full_view.png")

zone = pre.last_zone
zone_edge = cv2.morphologyEx(zone, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
view[zone_edge > 127] = (0, 255, 0)