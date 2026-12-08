import base64
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

import cv2
import numpy as np

from cv_module import CVModule
from cv_module.engine import score_frame
from cv_module.scoring import normalize_mask, score_masks
from cv_module.topics import TOPIC_FILE_MAP, load_template


class ScoringTest(TestCase):
    def test_existing_templates_score_against_themselves(self):
        for topic_id, name in TOPIC_FILE_MAP.items():
            with self.subTest(topic=name):
                mask = load_template(topic_id)
                self.assertEqual(mask.shape, (240, 320))
                self.assertEqual(set(np.unique(mask)), {0, 255})
                normalized = normalize_mask(mask)
                self.assertEqual(score_masks(normalized, normalized)["score"], 100.0)

                image_url = CVModule.get_topic_frame_image(topic_id)
                image_bytes = base64.b64decode(image_url.split(",", 1)[1])
                guide = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_UNCHANGED)
                self.assertEqual(guide.shape, (240, 320, 4))
                self.assertGreater(np.count_nonzero(guide[:, :, 3]), 0)

    def test_translation_and_scale_keep_similarity_high(self):
        mask = np.zeros((240, 320), dtype=np.uint8)
        cv2.fillPoly(mask, [np.array([(80, 80), (160, 40), (190, 100), (130, 170)])], 255)
        moved = cv2.warpAffine(mask, np.float32([[1, 0, 20], [0, 1, 10]]), (320, 240))
        scaled = cv2.resize(mask, (240, 180), interpolation=cv2.INTER_NEAREST)
        reference = normalize_mask(mask)
        self.assertEqual(score_masks(reference, normalize_mask(moved))["score"], 100.0)
        self.assertGreater(score_masks(reference, normalize_mask(scaled))["score"], 95.0)
        self.assertLess(score_masks(reference, normalize_mask(cv2.flip(mask, 1)))["score"], 85.0)
        self.assertIsNone(normalize_mask(np.zeros_like(mask)))

    def test_saved_image_flows_through_engine_with_comparison(self):
        path = Path(__file__).resolve().parent / "templates" / "rabbit.png"
        image = "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
        with patch("cv_module.engine.get_pre") as get_pre:
            get_pre.return_value.make_full_mask.return_value = (load_template(5), "ok")
            result = CVModule.evaluate_frame(image, 5)
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["score"], 5.0)
            self.assertEqual(result["iou"], 1.0)
            self.assertTrue(result["comparisonImageBase64"].startswith("data:image/png;base64,"))

            get_pre.return_value.make_full_mask.return_value = (None, "no_hand")
            result = CVModule.evaluate_frame(image, 5)
            self.assertEqual(result["status"], "no_hand")
            self.assertIsNone(result["score"])
            self.assertIsNone(result["comparisonImageBase64"])

    def test_bad_inputs_are_reported_without_running_detection(self):
        self.assertEqual(score_frame("abc", 5)["status"], "invalid_image")
        self.assertEqual(score_frame("data:image/jpeg;base64,", 5)["status"], "invalid_image")
        self.assertEqual(score_frame("abc", 999)["status"], "invalid_topic")


if __name__ == "__main__":
    main()
