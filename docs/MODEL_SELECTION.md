# Provisional model selection

The selected models are pinned, SHA-256 verified, and run through ONNX Runtime.
Selection is provisional pending target-hardware measurements and labeled data.
See [model inventory](../MODELS.md) and [benchmark observations](WAVE_1_REPORT.md).

| Slot | Selected | Why this export | Alternatives considered |
|---|---|---|---|
| Object detection | Megvii YOLOX Nano FP32, 3,659,407 bytes | Apache-2.0, 416-square input, published upstream plus digest-matched Hugging Face mirror. On four identical-array CPU runs, 9–37 ms against 629–770 ms for OpenCV Zoo YOLOX INT8. | OpenCV Zoo YOLOX 640 INT8 frequently exceeded the freshness budget in the concurrent replay. RT-DETR requires a separate benchmark. Ultralytics packaging carries different license obligations. |
| Terrain | Depth Anything V2 Small UINT8, 27,258,801 bytes | Apache-2.0 Small weights, dynamic dimensions, relative inverse depth, ONNX artifact under budget | MiDaS Small is a candidate for a measured latency and terrain comparison. |
| Sound | YAMNet ONNX, 16,093,603 bytes | Published Apache-2.0 export, waveform input, relevant AudioSet labels | EfficientAT could reduce inference costs but its preprocessing and ONNX export require separate verification. |

The source packages, model architecture, export and trained parameters are distinct.
The repository distributes code and metadata. The executable and any local Piper
voice are independently supplied. Training-data rights and mobile redistribution
should be reviewed before packaging. The four-run detector comparison measured inference alone. Selection did not include comparative real-world accuracy. Thresholding, output validation, and preprocessing
tests are in `tests/test_model_adapters.py`.

## Phase 2 provisional choices

On the same ten short prompts per synthetic Flite voice, trimmed Wav2Vec2
matched 4/10 (slt) and 5/10 (awb). Whisper tiny.en ONNX matched 9/10 and
7/10. These are development checks only. The quantized export runs locally
with the existing CPU runtime. YuNet and SFace provide local face alignment
and embedding without requiring a remote identity service. Neither has been
evaluated on people here. System Tesseract was available for local generated
text checks without provisioning RapidOCR. See [model records](../MODELS.md).
No mobile performance or accuracy ranking is established.

## Phase 2.2 detector comparison

[Generated development run](https://github.com/Vedant-Sood/floodlights/actions/runs/50650192511)
on Ubuntu x86-64, ONNX Runtime 1.32 CPU, one thread, 30 timed calls per model.

| COCO export | Model bytes | p50 ms | p95 ms | Generated chairs matched |
| --- | ---: | ---: | ---: | ---: |
| YOLOX Nano | 3,659,407 | 20.40 | 20.59 | 2 of 2 |
| YOLOX Tiny | 20,219,662 | 77.41 | 77.91 | 2 of 2 |

Keep Nano on the live path. Tiny is a separately provisioned comparison
model. The shared drawing and one noise image cannot rank field accuracy.
Neither mobile RAM nor acoustic latency was measured. See
[method and limitations](DETECTOR_EVALUATION.md).

## Phase 2.3 snapshot experiment

A pretrained SmolVLM-256M-Instruct bundle provides an aligned vision
encoder and language decoder. The existing fast detector remains the
default. A larger model would need a separate resource evaluation.
Combining unrelated weights would lack a learned mapping between
image and text features. The optional model uses one global view to
bound cost. Small objects, crowded scenes and unusual angles remain difficult.

[Ten generated probes](https://github.com/Vedant-Sood/floodlights/actions/runs/50651815581)
at 4a6abe6 used Ubuntu x86-64, Python 3.12 and ONNX Runtime 1.32.0 CPU
with one thread per session. The model returned Chair for four versions
of one drawing, including a partial and a wide view, and Table for a
table. The noun filter rejected Cups for one cup, Symbol for a ball,
Numberless for noise, Bird for gray and Number for stripes. The app
also rejects a flat view before inference. These are development examples.
Do not derive a field accuracy estimate from them.

The raw probe took 3.47–3.55 seconds per image, including artifact checks
and session loading. Peak process RSS was 451,604 KiB. This excludes the
desktop pipeline, child startup and audio delivery. Phone performance,
thermal limits and field accuracy are unknown. See [instructions](MULTIMODAL.md).
