"""Development-only inspection of one public model revision. No inference or code loading."""

import hashlib
import json

import httpx

MODEL = "HuggingFaceTB/SmolVLM-256M-Instruct"
REVISION = "d039ab0d4b9311b617e8ffec1d06c8464364aeb3"
TOKENIZER_SHA = "5ece781dc8d2b2f3e2f289ca0ae50b17cfc27dd27bfe7971bb8241e0b964331a"
PATHS = {
    "onnx/decoder_model_merged_q4.onnx",
    "onnx/embed_tokens_int8.onnx",
    "onnx/vision_encoder_q4.onnx",
}

with httpx.Client(timeout=45, follow_redirects=True, trust_env=False) as client:
    url = f"https://huggingface.co/api/models/{MODEL}/revision/{REVISION}?blobs=true"
    info = client.get(url).raise_for_status().json()
    assert info["sha"] == REVISION
    for file in info["siblings"]:
        if file["rfilename"] in PATHS:
            print(file["rfilename"], file["size"], file["lfs"]["sha256"])
    url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/tokenizer.json"
    with client.stream("GET", url) as response:
        response.raise_for_status()
        payload = bytearray()
        for chunk in response.iter_bytes():
            payload.extend(chunk)
            if len(payload) > 3548256:
                raise ValueError("Unexpected tokenizer size.")
    assert hashlib.sha256(payload).hexdigest() == TOKENIZER_SHA
    data = json.loads(payload)
    vocab = data["model"]["vocab"]
    vocab.update({t["content"]: t["id"] for t in data["added_tokens"]})
    for part in [
        "<|im_start|>",
        "User",
        ":",
        "<fake_token_around_image>",
        "<global-img>",
        "<image>",
        "What",
        "Ġis",
        "Ġthe",
        "Ġmain",
        "Ġobject",
        "Ġin",
        "Ġthis",
        "Ġimage",
        "?",
        "ĠAnswer",
        "Ġwith",
        "Ġone",
        "Ġword",
        ".",
        "<end_of_utterance>",
        "Ċ",
        "Assistant",
        "Name",
        "Ġa",
        "Ġsingle",
        "Ġnoun",
        "Ġonly",
        "Ġphoto",
    ]:
        print("token", part, vocab.get(part))
    print("merges", data["model"]["merges"][:3])
