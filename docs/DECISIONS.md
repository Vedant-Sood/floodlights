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
- D-011. Select quantized Whisper tiny.en ONNX over Wav2Vec2 for short English commands after generated speech comparisons. Retain keyboard control and require typed confirmation for sensitive actions.
- D-012. Use local saved routes for offline guidance. Remote routing requires explicit provider selection. Avoid persistent provider caches pending a terms review.
- D-013. Gate enrollment on consent, consistent observations and encrypted storage. Reject unusable keyrings without automatic fallback.
- D-014. Use system Tesseract through bounded local pipes for optional OCR. This desktop exception avoids another model download and requires separate mobile review.
- D-015. Use successful 100 ms reads to monitor live capture separately from completed model windows. Keep the 500 ms stall limit and independent inference freshness checks.
- D-016. Let one bounded voice request run off the command worker. Only the command worker acts on recognized text. A typed command cancels the pending voice result.

- D-017. Use the pinned Nano export input contract and keep diagnostic observation separate from alert delivery. See PERCEPTION.md.

- D-018. Recover from overload throttling only after sustained fast inference, with growing waits after relapses, to avoid repeated terrain pause and resume notices.
- D-019. Require a post-resumption depth capture before clearing the terrain pause. Discard audio overlap and temporal evidence across overflows. Recheck route announcements against the current location at dispatch.

- D-020. Keep the default detector on Nano. Compare Tiny separately with the same labels. Generated fixtures cannot rank field accuracy.
- D-021. Use an aligned vision encoder and language decoder only on request. A short-lived ONNX process trades repeated startup cost for cancellation and memory release. Restrict output to one permitted noun with uncertainty. Keep hazard decisions independent.

- D-022. Record structured kind, capture stamp and metric validity at hazard dispatch. Keep the silent evaluation recorder separate from physical playback. Count late and duplicate alerts separately, and exclude degraded negatives from the usable background rate.
- D-023. Evaluate dynamic 8-bit exports outside the deployment cache. Both conversions missed the two generated chairs in the development probe. The default FP32 detector saw both. Keep the current detector and sound model pending independent labels and target hardware timings.

- D-024. Keep the existing age limits and CPU defaults. The 640 × 360 benchmark missed the 10 FPS target on this shared host. See PERFORMANCE.md for each open target and mitigation. Capture and inference do not establish audible delivery.

- D-025. Build a console wheel plus an unsigned one-file Windows test artifact. Keep PyInstaller and pipx in the separate locked packaging group. Use the same CLI and fixed speech and snapshot worker roles, with private data on pipes. Provision weights independently.
- D-026. Exercise the installed program on generated inputs using the same pinned models as the source replay. Limit CI uploads to explicit distribution files and notices, on project pushes only. Keep hardware acceptance independent.
