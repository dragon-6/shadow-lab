import os
import sys
import cv2
import numpy as np

path = sys.argv[1]
out_name = sys.argv[2]
target_h = 180
if len(sys.argv) > 3:
    target_h = int(sys.argv[3])

img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
if img is None:
    print("이미지를 못 읽음:", path)
    sys.exit()

if img.ndim == 3 and img.shape[2] == 4:
    alpha = img[:, :, 3].astype(np.float32) / 255.0
    rgb = img[:, :, :3].astype(np.float32)
    white = np.full_like(rgb, 255)
    mixed = rgb * alpha[:, :, None] + white * (1 - alpha[:, :, None])
    img = mixed.astype(np.uint8)

if img.ndim == 3:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
else:
    gray = img

_, line = cv2.threshold(gray, 160, 255, cv2.THRESH_BINARY_INV)
kernel = np.ones((3, 3), np.uint8)
line = cv2.morphologyEx(line, cv2.MORPH_CLOSE, kernel)

contours, _ = cv2.findContours(line, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
if len(contours) == 0:
    print("외곽선을 못 찾음")
    sys.exit()

mask = np.zeros_like(line)
cv2.drawContours(mask, contours, -1, 255, thickness=cv2.FILLED)

x, y, w, h = cv2.boundingRect(mask)
crop = mask[y:y + h, x:x + w]

scale = min(target_h / h, 280 / w)
new_w = max(1, int(w * scale))
new_h = max(1, int(h * scale))
big = cv2.resize(crop, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
big = cv2.GaussianBlur(big, (7, 7), 0)
_, big = cv2.threshold(big, 127, 255, cv2.THRESH_BINARY)

canvas = np.zeros((240, 320), np.uint8)
ox = (320 - new_w) // 2
oy = (240 - new_h) // 2
canvas[oy:oy + new_h, ox:ox + new_w] = big

os.makedirs("templates", exist_ok=True)
cv2.imwrite(os.path.join("templates", out_name), canvas)

ratio = round(float((canvas > 127).sum()) / (320 * 240), 3)
print("저장:", out_name, "크기", new_w, "x", new_h, "화면 대비 면적", ratio)
if oy < 20 or ox < 20:
    print("주의: 가장자리 여백이 20픽셀보다 작음")