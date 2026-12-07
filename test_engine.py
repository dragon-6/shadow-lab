import base64
from cv_module.engine import score_frame


def to_base64(path):
    with open(path, "rb") as f:
        return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("utf-8")


def show(title, result):
    print(title, {k: v for k, v in result.items() if k != "mask"})


rabbit = to_base64("test_images_320/2_rabbit_a.jpg")
nohand = to_base64("test_images_320/0_nohand_a.jpg")

show("토끼 사진, 토끼 주제", score_frame(rabbit, 5))
show("토끼 사진, 새 주제", score_frame(rabbit, 1))
show("손 없는 사진", score_frame(nohand, 5))
show("잘못된 이미지", score_frame("abc", 5))
show("없는 주제", score_frame(rabbit, 99))