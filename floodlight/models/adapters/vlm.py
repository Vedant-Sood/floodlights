"""Single-view SmolVLM probe. No free-form model output enters the assistant."""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray

from floodlight.io.offline import protect_offline_process
from floodlight.models.download import verified
from floodlight.models.registry import model_cache, registry
from floodlight.models.runtime import open_session

SIDE = 512
PATCHES = 64
HIDDEN = 576
VOCABULARY = 49280
LAYERS = 30
# Only descriptive, low-stakes nouns. Never expose generated directions,
# identities, road signals, distances, commands or text read from an image.
OBJECTS = frozenset(
    {
        "bag",
        "ball",
        "bed",
        "bench",
        "bicycle",
        "book",
        "bottle",
        "bowl",
        "box",
        "building",
        "cabinet",
        "chair",
        "clock",
        "computer",
        "couch",
        "cup",
        "desk",
        "flower",
        "lamp",
        "laptop",
        "monitor",
        "mug",
        "painting",
        "phone",
        "plant",
        "shelf",
        "sofa",
        "suitcase",
        "table",
        "television",
        "tree",
        "vase",
        "window",
    }
)


def prepare(image: NDArray[np.uint8]) -> NDArray[np.uint8]:
    """Preserve aspect ratio in one square global view with neutral padding."""
    if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8 or not image.size:
        raise ValueError("Expected a nonempty BGR frame.")
    height, width = image.shape[:2]
    ratio = SIDE / max(width, height)
    w, h = max(1, round(width * ratio)), max(1, round(height * ratio))
    x, y = (SIDE - w) // 2, (SIDE - h) // 2
    square = np.full((SIDE, SIDE, 3), 128, dtype=np.uint8)
    square[y : y + h, x : x + w] = cv2.resize(image, (w, h), interpolation=cv2.INTER_LANCZOS4)
    return square


def pixels(square: NDArray[np.uint8]) -> NDArray[np.float32]:
    if square.shape != (SIDE, SIDE, 3) or square.dtype != np.uint8:
        raise ValueError("Invalid snapshot format.")
    rgb = square[:, :, ::-1].transpose(2, 0, 1)
    values = np.ascontiguousarray(rgb[None, None], dtype=np.float32)
    values /= np.float32(127.5)
    values -= 1
    return values


def checked(array: NDArray[np.float32], shape: tuple[int, ...]) -> NDArray[np.float32]:
    if array.shape != shape or array.dtype != np.float32 or not np.isfinite(array).all():
        raise ValueError("Incompatible SmolVLM result.")
    return array


def model_files() -> dict[str, Path]:
    manifest = registry(multimodal=True)
    paths = {}
    for name in ("smol_vision", "smol_embed", "smol_decoder", "smol_tokenizer"):
        spec = manifest[name]
        path = spec.path(model_cache())
        if not verified(path, spec):
            raise FileNotFoundError("Run floodlight models pull --id vlm.")
        paths[name] = path
    return paths


def noun(answer: str) -> str | None:
    """Require a whole, recognized noun. Reject instructions and extra tokens."""
    answer = answer.strip().lower().removesuffix(".")
    for article in ("a ", "an ", "the "):
        if answer.startswith(article):
            answer = answer[len(article) :]
            break
    return answer if answer in OBJECTS else None


def _prompt(path: Path) -> tuple[list[int], dict[int, str]]:
    # Fixed prompt in the pinned export's chat template. All pieces except
    # "Assistant" are single vocabulary entries. No user prompt is accepted.
    data = json.loads(path.read_bytes())
    vocab = data["model"]["vocab"]
    vocab.update({t["content"]: t["id"] for t in data["added_tokens"]})
    parts = list("Assistant")
    for left, right in data["model"]["merges"]:
        if len(parts) == 1:
            break
        i = 0
        while i + 1 < len(parts):
            if parts[i] == left and parts[i + 1] == right:
                parts[i : i + 2] = [left + right]
            i += 1
    question = "What Ġis Ġthe Ġmain Ġobject Ġin Ġthis Ġimage ? ĠAnswer Ġwith Ġone Ġword ."
    pieces = [
        "<|im_start|>",
        "User",
        ":",
        "<fake_token_around_image>",
        "<global-img>",
        *(["<image>"] * PATCHES),
        "<fake_token_around_image>",
        *question.split(),
        "<end_of_utterance>",
        "Ċ",
        *parts,
        ":",
    ]
    return [vocab[word] for word in pieces], {i: word for word, i in vocab.items()}


def _generate(square: NDArray[np.uint8], files: dict[str, Path]) -> str:
    ids, lookup = _prompt(files["smol_tokenizer"])
    vision = open_session(files["smol_vision"], [], 1)
    features = vision.run(
        ["image_features"],
        {
            "pixel_values": pixels(square),
            "pixel_attention_mask": np.ones((1, 1, SIDE, SIDE), dtype=np.bool_),
        },
    )[0]
    checked(features, (1, PATCHES, HIDDEN))
    del vision
    embed = open_session(files["smol_embed"], [], 1)
    decoder = open_session(files["smol_decoder"], [], 1)
    keys = [f"{i}.{role}" for i in range(LAYERS) for role in ("key", "value")]
    names = ["logits", *(f"present.{key}" for key in keys)]
    cache = {f"past_key_values.{k}": np.empty((1, 3, 0, 64), dtype=np.float32) for k in keys}
    answer: list[str] = []
    offset = 0
    for _ in range(7):
        hidden = embed.run(["inputs_embeds"], {"input_ids": np.array([ids], dtype=np.int64)})[0]
        checked(hidden, (1, len(ids), HIDDEN))
        if offset == 0:
            hidden[:, 5 : 5 + PATCHES, :] = features
        total = offset + len(ids)
        outputs = decoder.run(
            names,
            {
                "inputs_embeds": hidden,
                "attention_mask": np.ones((1, total), np.int64),
                "position_ids": np.arange(offset, total, dtype=np.int64)[None],
                **cache,
            },
        )
        scores = checked(outputs[0], (1, len(ids), VOCABULARY))
        best = int(np.argmax(scores[0, -1]))
        piece = lookup.get(best)
        if piece == "<end_of_utterance>":
            return "".join(answer).replace("Ġ", " ").strip()
        if not piece or piece.startswith("<"):
            return ""
        answer.append(piece)
        for key, value in zip(keys, outputs[1:], strict=True):
            cache[f"past_key_values.{key}"] = checked(value, (1, 3, total, 64))
        offset = total
        ids = [best]
    return ""


def identify(square: NDArray[np.uint8]) -> str | None:
    """Single bounded request using only pinned local files."""
    return noun(_generate(square, model_files()))


def main() -> None:
    """One fixed-length BGR frame in, one allowlisted noun or abstention out."""
    protect_offline_process()
    cv2.setNumThreads(1)
    length = SIDE * SIDE * 3
    data = sys.stdin.buffer.read(length + 1)
    if len(data) != length:
        raise SystemExit(2)
    try:
        answer = identify(np.frombuffer(data, np.uint8).reshape(SIDE, SIDE, 3))
    except FileNotFoundError:
        raise SystemExit(3) from None
    sys.stdout.write(answer or "")


if __name__ == "__main__":
    main()
