# Models

Model downloads are explicit and are verified before use. The runtime reads them locally.
The three Wave 1 weights total 47,011,811 bytes. Provider and artifact selection is
tracked in the [registry](floodlight/models/registry.yaml), including exact file sizes,
pinned revisions, input shapes, preprocessing, and SHA-256 checksums.

- **Object detection.** Megvii YOLOX Nano 0.1.1rc0 FP32, Apache-2.0.
  [Upstream license](https://github.com/Megvii-BaseDetection/YOLOX/blob/0.1.1rc0/LICENSE) ·
  [Digest-matched mirror](https://huggingface.co/inference4j/yolox-nano/tree/4c44ccc2c002e2b466fdccb67f3213ef4d6194e2)
- **Relative depth.** Depth Anything V2 Small, ONNX Community UINT8 export, Apache-2.0.
  [Canonical model](https://huggingface.co/depth-anything/Depth-Anything-V2-Small) ·
  [Pinned ONNX model card](https://huggingface.co/onnx-community/depth-anything-v2-small/tree/4472b7362082ad9968fee890ca0f1e5aca36b93d)
- **Audio events.** YAMNet, zeropointnine ONNX export, Apache-2.0.
  [Canonical source](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet) ·
  [Pinned ONNX model card](https://huggingface.co/zeropointnine/yamnet-onnx/tree/ac2ca3bd45d12ec1f19f1144205ea529b4e9dedf)
- **Optional Piper speech.** ⚠ Piper's current upstream engine is GPL-3.0.
  Users supply a local executable and voice with its own license. The default uses pyttsx3.
  [Piper license](https://github.com/OHF-Voice/piper1-gpl/blob/main/LICENSE.md)

## Phase 2 optional files

The [optional manifest](floodlight/models/optional.yaml) records exact source
revisions, byte counts and SHA-256 digests. These files require explicit
provisioning. No weights are bundled.

- [Whisper tiny.en](https://huggingface.co/onnx-community/whisper-tiny.en/tree/794207fec2761281fe63a23a94b7e9f53a4efbc1) quantized encoder, decoder and vocabulary. Export metadata lists Apache-2.0. See also [upstream MIT terms](https://github.com/openai/whisper/blob/main/LICENSE).
- [YuNet MIT](https://huggingface.co/opencv/face_detection_yunet/blob/3cc26e7f1014a5ee5d74a42acee58bafc9d0a310/LICENSE) and [SFace Apache-2.0](https://huggingface.co/opencv/face_recognition_sface/blob/3d7082438a6e4551e840c9b2bb60b71e8da4b524/LICENSE) use the OpenCV exports.

These labels do not establish training data permissions or packaged
redistribution rights. Tesseract and its English language data are external
system prerequisites for reading text. Review the installed distribution separately.

### Optional evaluation model

YOLOX Tiny 0.1.1rc0 FP32, Apache-2.0 per the
[COCO export card](https://huggingface.co/inference4j/yolox-tiny/tree/26fe469d123768f9644f692b7870915d74994bdc).
Revision, byte count and SHA-256 are in floodlight/models/optional.yaml.
The offline evaluator compares this export with Nano. No live detector
switch or redistribution of model weights is included.

### Optional snapshot bundle

`floodlight models pull --id vlm` installs four pinned files from
[SmolVLM-256M-Instruct](https://huggingface.co/HuggingFaceTB/SmolVLM-256M-Instruct/tree/d039ab0d4b9311b617e8ffec1d06c8464364aeb3).
The upstream model card lists Apache-2.0. The
[snapshot manifest](floodlight/models/multimodal.yaml) records each digest
and size. The Q4 vision encoder and merged decoder, INT8 token embeddings
and tokenizer JSON total 182,281,968 bytes. No remote Python code is used.

| Locally installed selection | Artifact bytes |
| --- | ---: |
| Core detector, depth and sound | 47,011,811 |
| Core plus snapshot | 229,293,779 |
| Core, snapshot and English voice | 270,878,646 |
| Above plus YuNet and SFace | 309,807,588 |
| All of the above plus evaluation-only Tiny | 330,027,250 |

File sizes exclude the runtime, dependencies, staging files and memory.
The last two sets exceed 300 MB. Review model and training data terms
separately before distributing weights. See [measurements](docs/MODEL_SELECTION.md).
