import os
import cv2

os.makedirs("test_images_320", exist_ok=True)

for file in sorted(os.listdir("test_images")):
    if not file.lower().endswith((".jpg", ".jpeg", ".png")):
        continue
    img = cv2.imread(os.path.join("test_images", file))
    if img is None:
        continue
    h, w = img.shape[:2]
    new_w = min(w, int(h * 4 / 3))
    new_h = int(new_w * 3 / 4)
    x = (w - new_w) // 2
    y = (h - new_h) // 2
    crop = img[y:y + new_h, x:x + new_w]
    small = cv2.resize(crop, (320, 240), interpolation=cv2.INTER_AREA)
    cv2.imwrite(os.path.join("test_images_320", file), small)
    print("저장:", file)