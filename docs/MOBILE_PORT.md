# Phone port assessment

**NOT_STARTED on hardware.** This is a mapping for a future implementation.
No APK, iOS app, phone benchmark or phone safety evaluation exists. A desktop
ONNX graph may require unsupported operators or use too much memory.

## What fits on disk

The checked model files total 47,011,811 bytes for core sensing or
127,525,620 bytes with Whisper, YuNet and SFace. The optional 182,281,968
byte snapshot bundle takes the combined set to 309,807,588 bytes, above
the 300 MB goal. Exclude Tiny, a comparison-only model. See [the manifest
inventory](../MODELS.md). Application binaries, system voices, temporary
files, activation tensors and runtime memory are additional costs.

The 1.5 GB RAM goal applies to the running application. Desktop process
measurements in [performance](PERFORMANCE.md) cannot verify it on a phone.
The small 8-bit detector candidates missed both development drawings.
Retain the FP32 reference until authorized calibration data and held-out
comparisons justify a change.

## Map the desktop components

| Desktop contract | Android candidate | iOS candidate |
|---|---|---|
| core/types, freshness, geometry, calibration, tracker and hazards | Kotlin data classes, monotonic elapsed time, deterministic tests | Swift value types, continuous clock, same fixtures |
| core/arbiter, health, fusion and phrasing | Priority queue with one serialization point and accessible strings | Single actor for decisions, localized VoiceOver-readable text |
| io/frame_source and workers/vision | CameraX ImageAnalysis, keep only latest, unmirror and rotate explicitly | AVFoundation video data output, discard late frames, normalize rotation |
| io/audio_source and workers/audio | AudioRecord with capture timestamps and format negotiation | AVAudioEngine input tap and AVAudioConverter with host timestamps |
| models/registry, download, runtime and adapters | App-private verified downloads, ONNX Runtime Mobile CPU first, evaluate NNAPI | App container, pinned downloads, ONNX Runtime Mobile CPU first, evaluate Core ML |
| io/audio_out, earcons, tts_child and haptics | AudioTrack, TextToSpeech with offline voice, VibratorManager | AVAudioSession, AVAudioEngine, AVSpeechSynthesizer, Core Haptics |
| core/intents, scene and workers/assistant | TalkBack actions and keyboard, explicit local Whisper capture | VoiceOver actions and keyboard, same on-device command grammar |
| navigation, core/guidance, io/location and providers | Fused Location Provider with accuracy and age checks, saved routes | Core Location with freshness and uncertainty checks, saved routes |
| core/people and storage/face_store | Consent gate, Android Keystore protected key, encrypted app files | Consent gate, Keychain protected key, file protection |
| OCR and workers/snapshot | Separate optional cancellable on-device inference | Same, release on memory pressure or backgrounding |
| app, watchdog, replay, exercise and evaluation | Foreground lifecycle, structured cancellation, instrumented replay | AV session interruption handling, task cancellation, instrumented replay |

## Preserve these boundaries

1. Convert source timestamps to one monotonic domain. Invalidate old samples
   across restarts. Keep bearing relative to the actual camera orientation.
   Recalibrate for the lens, crop and mount. Never convert relative depth to
   metric distance without validated scale.
2. Match the input tensors, class maps, padding, coordinate restoration and
   postprocessing against desktop fixtures. Confirm integer and Q4 operator
   support and execution provider placement for each target. Measure first
   load, thermal throttling and sustained concurrent inference.
3. Keep hazard alerts independent of descriptions and maps. Cancel optional
   work first. Never silently change detector precision, rate or thresholds.
   Report lost sensors, missing permissions, muted routes or failed audio.
   Keep traffic colors outside crossing guidance and mono sound direction unknown.
4. Check background restrictions, Bluetooth route changes, phone calls and
   speech interruption. Use an independent earcon path. Measure physical
   output from labelled onset and check tactile output on each device.
   A vibration API return cannot confirm perception.
5. Verify offline behavior at the OS boundary, exclude private assets from
   backups and logs, and test key loss and deletion. Keep enrollment and
   network access off by default. Review map terms, licenses, privacy notices
   and permissions per platform. No phone call or messaging behavior is implied.

## Evidence required before changing status

Record device model, OS, execution provider, quantization, model and dataset
hashes and the actual revision. Compare per-class recall, false and late
alerts, duplicates, thermal and energy behavior and peak process memory.
Test low power, suspend, recovery and permissions. Evaluate spoken controls
with TalkBack and VoiceOver users under supervision and keep established
mobility aids in use. [Hardware gates](HUMAN_TODO.md) remain open.
