import os
import cv2

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")

TOPIC_FILE_MAP = {
    1: "bird",
    2: "cat",
    3: "cow",
    4: "dolphin",
    5: "rabbit",
    6: "deer",
    7: "snail",
    8: "swan",
    9: "wolf",
}

TOPIC_KOREAN = {
    1: "새",
    2: "고양이",
    3: "소",
    4: "돌고래",
    5: "토끼",
    6: "사슴",
    7: "달팽이",
    8: "백조",
    9: "늑대",
}

cache = {}


def get_topics():
    topics = {}
    for topic_id in TOPIC_FILE_MAP:
        topics[TOPIC_KOREAN[topic_id]] = topic_id
    return topics


def load_template(topic_id, width=320, height=240):
    key = (topic_id, width, height)
    if key in cache:
        return cache[key]
    if topic_id not in TOPIC_FILE_MAP:
        return None
    path = os.path.join(TEMPLATE_DIR, TOPIC_FILE_MAP[topic_id] + ".png")
    img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        return None
    if img.shape[1] != width or img.shape[0] != height:
        img = cv2.resize(img, (width, height), interpolation=cv2.INTER_LINEAR)
    _, img = cv2.threshold(img, 127, 255, cv2.THRESH_BINARY)
    cache[key] = img
    return img