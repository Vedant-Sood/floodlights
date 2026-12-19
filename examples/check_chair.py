"""Offline development probe for the pinned Nano input contract."""

import cv2
import numpy as np
import yaml

from floodlight.core.types import Frame
from floodlight.io.offline import protect_offline_process
from floodlight.models.adapters.detector import YoloX
from floodlight.models.download import verified
from floodlight.models.registry import MODEL_DIR, model_cache, registry
from floodlight.models.runtime import open_session


def chair(i):
    a = np.full((416, 416, 3), 211, np.uint8)
    cv2.rectangle(a, (0, 270), (416, 416), (159, 172, 183), -1)
    cv2.ellipse(a, (210, 339), (120, 26), 0, 0, 360, (128, 135, 151), -1)
    c = (31, 45, 62) if i % 2 else (101, 40, 30)
    for x, y in [(128, 221), (278, 221), (161, 177), (306, 177)]:
        cv2.line(a, (x, y), (x, y + 145), (27, 27, 27), 11)
    cv2.rectangle(a, (154, 50), (317, 187), c, -1)
    cv2.rectangle(a, (160, 55), (310, 175), tuple(k + 8 for k in c), -1)
    cv2.fillConvexPoly(
        a, np.array([(115, 218), (155, 170), (318, 170), (290, 222), (290, 232), (116, 232)]), c
    )
    cv2.fillConvexPoly(
        a, np.array([(118, 218), (155, 170), (318, 170), (290, 222)]), tuple(k + 12 for k in c)
    )
    return cv2.GaussianBlur(a, (5, 5), 1)


def main():
    protect_offline_process()
    spec = registry()["detector"]
    path = spec.path(model_cache())
    if not verified(path, spec):
        raise SystemExit("Run floodlight models pull --id detector")
    session = open_session(path, [], 1)
    labels = yaml.safe_load((MODEL_DIR / "coco.yaml").read_text(encoding="utf8"))
    detector = YoloX(session, labels, dict.fromkeys(labels.values(), 0.45))
    for i in range(2):
        image = chair(i)
        old = (image[:, :, ::-1] / 255 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        scores = []
        for pixels in (old, image):
            tensor = pixels.transpose(2, 0, 1)[None].astype("float32")
            raw = session.run(None, {session.get_inputs()[0].name: tensor})[0][0]
            scores.append(float((raw[:, 4] * raw[:, 5 + 56]).max()))
        print("Generated chair", i, "normalized RGB vs raw BGR, uncalibrated scores", scores)
        objects = detector(Frame(0, image, "synthetic"))
        if not any(d.label == "chair" for d in objects):
            raise SystemExit("Chair missing from production decoder.")


if __name__ == "__main__":
    main()
