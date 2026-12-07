import os
import base64
from cv_module.engine import score_frame

names = ["bird", "cat", "cow", "dolphin", "rabbit"]
folder = "debug_frames"

for file in sorted(os.listdir(folder)):
    if not file.endswith(".jpg"):
        continue
    raw = open(folder + "/" + file, "rb").read()
    text = "data:image/jpeg;base64," + base64.b64encode(raw).decode()
    answer = file.split("_")[0]
    if answer not in names:
        continue
    kind = "bad" if "bad" in file else "good"

    ious = []
    for i in range(5):
        result = score_frame(text, i + 1)
        if result["iou"] is None:
            ious.append(0.0)
        else:
            ious.append(result["iou"])

    own = score_frame(text, names.index(answer) + 1)
    best = names[ious.index(max(ious))]
    mark = "O" if best == answer else "X"
    print(file, kind, "정답:", answer, "1등:", best, mark)
    print("   iou", ious)
    print("   status", own["status"], "점수", own["score"], "coverage", own["coverage"], "outside", own["outside_ratio"])