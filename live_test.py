import os
import time
import base64
import cv2
import numpy as np
from cv_module.engine import score_frame
from cv_module.topics import load_template

names = {1: "bird", 2: "cat", 3: "cow", 4: "dolphin", 5: "rabbit"}
topic_id = 1
count = 0
save_time = None
os.makedirs("debug_frames", exist_ok=True)
cap = cv2.VideoCapture(0)


def crop_frame(raw):
    h, w = raw.shape[:2]
    new_w = int(h * 4 / 3)
    if new_w <= w:
        x = (w - new_w) // 2
        raw = raw[:, x:x + new_w]
    else:
        new_h = int(w * 3 / 4)
        y = (h - new_h) // 2
        raw = raw[y:y + new_h, :]
    return cv2.resize(raw, (320, 240), interpolation=cv2.INTER_AREA)


while True:
    ok, raw = cap.read()
    if not ok:
        break
    frame = crop_frame(raw)
    _, buf = cv2.imencode(".jpg", frame)
    text = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()
    result = score_frame(text, topic_id)

    show = frame.copy()
    if result["mask"] is not None:
        hand = result["mask"] > 0
        green = np.zeros_like(show)
        green[:, :, 1] = 255
        show[hand] = (show[hand] * 0.5 + green[hand] * 0.5).astype(np.uint8)

    template = load_template(topic_id)
    template = (template > 0).astype(np.uint8) * 255
    contours, _ = cv2.findContours(template, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(show, contours, -1, (0, 0, 0), 2)

    show = cv2.flip(show, 1)
    show = cv2.resize(show, (640, 480))

    lines = [
        "topic " + str(topic_id) + " " + names[topic_id],
        "status " + result["status"],
        "score " + str(result["score"]),
        "iou " + str(result["iou"]),
        "coverage " + str(result["coverage"]),
        "outside " + str(result["outside_ratio"]),
    ]
    y = 25
    for line in lines:
        cv2.putText(show, line, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        y += 25

    if save_time is not None:
        left = save_time - time.time()
        if left > 0:
            cv2.putText(show, str(int(left) + 1), (290, 270), cv2.FONT_HERSHEY_SIMPLEX, 4, (255, 0, 0), 6)
        else:
            count += 1
            path = "debug_frames/" + names[topic_id] + "_" + str(count) + "_" + str(result["score"]) + ".jpg"
            cv2.imwrite(path, frame)
            print("저장:", path)
            save_time = None

    cv2.imshow("live_test", show)
    key = cv2.waitKey(1) & 0xFF
    if key == ord("q"):
        break
    if key in [ord("1"), ord("2"), ord("3"), ord("4"), ord("5")]:
        topic_id = int(chr(key))
    if key == ord("s"):
        save_time = time.time() + 5

cap.release()
cv2.destroyAllWindows()