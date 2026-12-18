# Decisions

- D-001. Use CPU ONNX Runtime as the baseline so models can run on both desktop targets and later on phones.
- D-002. Keep the attached brief as the existing repository's work.md and scope this delivery to Wave 1.
- D-003. Use the pinned upstream YOLOX Nano FP32 and Depth Anything V2 Small UINT8 exports plus YAMNet ONNX. The three verified weights fit within the 300 MB model budget.
- D-004. Use independent latest-sample queues and a cancellable desktop speech subprocess to keep slow model inference and speech off the alert loop.
- D-005. Permit configuration of mount pitch and report unknown distance when monocular estimates disagree. Retain a corridor warning for large clipped detections.
- D-006. Keep real-world verification and performance gates open until audio hardware, the reference laptop, and labeled clips are available.
- D-007. Follow the amended Wave 1 safety spec. Retain signal colors only in opt-in diagnostics, require directional evidence for association, and expire observations before dispatch.
- D-008. Switch from the initial 640-square YOLOX INT8 to YOLOX Nano FP32 after measuring model inference; keep the selected operating point provisional.
- D-009. Start each model on first input and take the latest sample again after loading. A missing sensor should never leave an unused ONNX session initializing at shutdown.
- D-010. Use capture age for output health and gate state updates after inference. A responsive worker may return only expired samples.
