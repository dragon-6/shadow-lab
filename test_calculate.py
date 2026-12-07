import os
import base64
import cv2
from cv_module import CVModule

files = sorted(os.listdir("test_images_320"))
print("파일", "새1", "고양이2", "소3", "돌고래4", "토끼5")

for file in files:
    img = cv2.imread("test_images_320/" + file)
    if img is None:
        continue
    _, buf = cv2.imencode(".jpg", img)
    text = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()
    scores = []
    for topic_id in [1, 2, 3, 4, 5]:
        scores.append(CVModule.calculate_score(text, topic_id))
    print(file, scores)