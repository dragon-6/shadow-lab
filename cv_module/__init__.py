import os
import random
import base64
import cv2
import numpy as np

class CVModule:

    TOPIC_FILE_MAP = {
        1: "bird",
        2: "cat",
        3: "cow",
        4: "dolphin",
        5: "rabbit",
    }
    @classmethod
    def process_mask(cls, base64_str: str) -> str:
        # 실구현: 입력 이미지를 실시간 이진화(마스킹)하여 Base64로 반환
        # 개발용: 그대로 반환
        return base64_str

    @classmethod
    def get_topic_frame_image(
        cls,
        topic_id: int,
        width: int = 320,
        height: int = 240
    ) -> str:
        # Frame 폴더에서 topic_id에 해당하는 PNG 파일을 읽어 지정된 해상도의 Base64로 반환
        # 현재 파일(cv_module/)의 상위(프로젝트 루트) 기준 Frame 폴더 경로
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        frame_dir = os.path.join(base_dir, "cv_module", "Frame")

        file_stem = cls.TOPIC_FILE_MAP.get(topic_id, "bird")
        file_path = os.path.join(frame_dir, f"{file_stem}.png")

        # 알파 채널(투명 배경)을 보존하기 위해 IMREAD_UNCHANGED 사용
        img = cv2.imread(file_path, cv2.IMREAD_UNCHANGED)

        if img is not None:
            if (img.shape[1], img.shape[0]) != (width, height):
                img = cv2.resize(img, (width, height), interpolation=cv2.INTER_AREA)
        else:
            # 파일을 찾지 못한 경우 투명 더미로 폴백 (서버 에러 방지)
            print(f"[CV Warning] Frame image not found: {file_path}")
            img = np.zeros((height, width, 4), dtype=np.uint8)

        _, buffer = cv2.imencode(".png", img)
        b64_str = base64.b64encode(buffer.tobytes()).decode("utf-8")
        return f"data:image/png;base64,{b64_str}"

    @classmethod
    def calculate_score(cls, base64_str: str, topic_id: int) -> float:
        from cv_module.engine import score_frame
        result = score_frame(base64_str, topic_id)
        if result["score"] is None:
            return 0.0
        return result["score"]
    
    @classmethod
    def get_topics(cls) -> dict:
        """주제 리스트와 ID 반환"""
        topics = { "새" : 1, "고양이" : 2, "소" : 3,
                    "돌고래" : 4, "토끼" : 5}
        return topics