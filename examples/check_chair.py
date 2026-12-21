"""Offline development probe for the pinned Nano input contract."""

import yaml

from floodlight.core.types import Frame
from floodlight.demo import chair
from floodlight.io.offline import protect_offline_process
from floodlight.models.adapters.detector import YoloX
from floodlight.models.download import verified
from floodlight.models.registry import MODEL_DIR, model_cache, registry
from floodlight.models.runtime import open_session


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
