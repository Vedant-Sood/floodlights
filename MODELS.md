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

## Download inventory

Each link identifies the exact revision used by the downloader. The columns
give the export's declared license, byte count and SHA-256 digest. The
weights, datasets and upstream implementations may have separate terms.

| Artifact | Export license | Bytes | SHA-256 |
|---|---|---:|---|
| [detector](https://huggingface.co/inference4j/yolox-nano/resolve/4c44ccc2c002e2b466fdccb67f3213ef4d6194e2/model.onnx) | Apache-2.0 | 3659407 | `c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d` |
| [depth](https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/4472b7362082ad9968fee890ca0f1e5aca36b93d/onnx/model_quantized.onnx) | Apache-2.0 | 27258801 | `fcf51f1b230362b28690bb9d1809bf0431f29cad20534e3f589bd7285547f20d` |
| [audio](https://huggingface.co/zeropointnine/yamnet-onnx/resolve/ac2ca3bd45d12ec1f19f1144205ea529b4e9dedf/yamnet.onnx) | Apache-2.0 | 16093603 | `1510041dce24a2e9e84ec546807ac408ae496da6d1ed41bc3ccba649623f8e19` |
| [yunet](https://huggingface.co/opencv/face_detection_yunet/resolve/3cc26e7f1014a5ee5d74a42acee58bafc9d0a310/face_detection_yunet_2023mar.onnx) | MIT | 232589 | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| [sface](https://huggingface.co/opencv/face_recognition_sface/resolve/3d7082438a6e4551e840c9b2bb60b71e8da4b524/face_recognition_sface_2021dec.onnx) | Apache-2.0 | 38696353 | `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79` |
| [voice](https://huggingface.co/onnx-community/whisper-tiny.en/resolve/794207fec2761281fe63a23a94b7e9f53a4efbc1/onnx/encoder_model_quantized.onnx) | Apache-2.0 (export metadata) | 10124993 | `e93ec822f16a8fd264e7de972ad17d615ea7334b75a52d54c50c2e18dd503a25` |
| [decoder](https://huggingface.co/onnx-community/whisper-tiny.en/resolve/794207fec2761281fe63a23a94b7e9f53a4efbc1/onnx/decoder_model_quantized.onnx) | Apache-2.0 (export metadata) | 30460688 | `2adcd415dd1ddfdd7a5a55d303a0925612869f7b0f7b810eada6069837128d1d` |
| [vocab](https://huggingface.co/onnx-community/whisper-tiny.en/resolve/794207fec2761281fe63a23a94b7e9f53a4efbc1/vocab.json) | Apache-2.0 (export metadata) | 999186 | `f6bd25a65e4e63ca31360e9fb11c7e4f9a391a78385d640acd814092dd6eee4f` |
| [tiny](https://huggingface.co/inference4j/yolox-tiny/resolve/26fe469d123768f9644f692b7870915d74994bdc/model.onnx) | Apache-2.0 | 20219662 | `427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7` |
| [smol_vision](https://huggingface.co/HuggingFaceTB/SmolVLM-256M-Instruct/resolve/d039ab0d4b9311b617e8ffec1d06c8464364aeb3/onnx/vision_encoder_q4.onnx) | Apache-2.0 | 63784987 | `95814e6629ec465e7cf98a44edcee67abc06d41faa0d1acc410cf8a956cab488` |
| [smol_embed](https://huggingface.co/HuggingFaceTB/SmolVLM-256M-Instruct/resolve/d039ab0d4b9311b617e8ffec1d06c8464364aeb3/onnx/embed_tokens_int8.onnx) | Apache-2.0 | 28385824 | `4b919b829fe2bf225e42431230c56891116f0149e5170e36c99bcc0cfae0d2ef` |
| [smol_decoder](https://huggingface.co/HuggingFaceTB/SmolVLM-256M-Instruct/resolve/d039ab0d4b9311b617e8ffec1d06c8464364aeb3/onnx/decoder_model_merged_q4.onnx) | Apache-2.0 | 86562901 | `e3fd81130e30715580cf148398e48e2925b6219bff75e17d2a77add35a363f65` |
| [smol_tokenizer](https://huggingface.co/HuggingFaceTB/SmolVLM-256M-Instruct/resolve/d039ab0d4b9311b617e8ffec1d06c8464364aeb3/tokenizer.json) | Apache-2.0 | 3548256 | `5ece781dc8d2b2f3e2f289ca0ae50b17cfc27dd27bfe7971bb8241e0b964331a` |
