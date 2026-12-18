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
