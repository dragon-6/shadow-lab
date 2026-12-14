import argparse
import base64
import json
from pathlib import Path

from cv_module import CVModule
from cv_module.engine import close_detector
from cv_module.topics import TOPIC_FILE_MAP


def main():
    parser = argparse.ArgumentParser(description="Score saved hand-pose images for a topic.")
    parser.add_argument("topic_id", type=int, choices=TOPIC_FILE_MAP)
    parser.add_argument("images", type=Path, nargs="+")
    args = parser.parse_args()

    for image in args.images:
        try:
            data = base64.b64encode(image.read_bytes()).decode("ascii")
        except OSError as error:
            parser.error(str(error))
        result = CVModule.evaluate_frame(data, args.topic_id)
        result.pop("comparisonImageBase64")
        print(json.dumps({"image": str(image), **result}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    finally:
        close_detector()
