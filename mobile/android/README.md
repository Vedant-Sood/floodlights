# Android replay proof

This is an experimental developer proof, not an assistive product release.
Floodlight supplements a cane or guide dog; keep using the established mobility
aid. It is not a crossing aid. Neither a message nor silence indicates that a
route is safe.
Only use this proof in a controlled, supervised setting; do not test on roads.

The first build runs a bundled synthetic timestamp fixture through a narrow
Java port of desktop replay merging and freshness checks. It displays each
accept/reject decision and compares the result to a desktop golden file. It
does not use camera, microphone, inference models, speech or live alerts,
and does not establish live sensor detection or phone hazard performance. GPS and crossing guidance, biometric identification and the
optional snapshot/VLM are out of scope. Snapshot descriptions must never gate
or suppress hazard alerts in a future sensor implementation.

## Build and install on an ordinary Android phone

Prerequisites: Android 6.0 (API 23) or newer on the phone; JDK 17, Android
SDK platform 35, the Android build tools and
platform tools (`adb`); use the Gradle wrapper in this directory. Initial
build setup needs network access to fetch Gradle and Android dependencies;
the application replay itself is offline. From a checkout of the intended
commit, run:

```sh
cd mobile/android
./gradlew testDebugUnitTest assembleDebug
sha256sum app/build/outputs/apk/debug/app-debug.apk app/src/main/assets/replay.csv
```

The debug APK is signed with a debug key, not a production signing key. Its
build and device behavior must be verified for the exact commit. Enable Developer
Options and USB debugging on the phone, connect it by USB, and accept the
phone's debugging authorization prompt. Confirm the intended device appears
as `device` in `adb devices`, then install:

```sh
adb devices
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Open **Floodlight Replay** from the launcher and select **Run offline replay**.
The status should say “Replay passed: matches desktop fixture.” The detail
area shows source, capture and processing timestamps, and decisions. A failure
status or exception indicates the comparison did not pass. For an automated
launcher and button check on a connected device, run
`./gradlew connectedDebugAndroidTest` from `mobile/android`. To compare the fixture using the actual desktop functions, run
`python mobile/android/desktop_fixture.py` from the repository root. These
checks cover merge order and freshness on this fixture; they do not establish
parity for the complete hazard pipeline.

The manifest requests no camera, microphone, location or network permissions.
If installation is blocked,
check SDK compatibility, available storage, USB authorization, and whether an
existing app has a conflicting signing key; preserve existing data before
removing any app. A build or installation failure is a failed validation, not a
passed replay. Disable USB debugging after the session if no longer needed.

## Model inventory

No model weights are needed for this replay proof. The following are the
expected desktop core artifacts, for planning and future integrity checking;
listing a digest is not evidence that an Android model has been installed,
executed, or verified. Source revisions, preprocessing, licenses, and the
full optional inventory are in [MODELS.md](../../MODELS.md) and
[registry.yaml](../../floodlight/models/registry.yaml).

| Desktop core artifact | Bytes | Expected SHA-256 |
| --- | ---: | --- |
| YOLOX Nano FP32 detector | 3,659,407 | `c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d` |
| Depth Anything V2 Small UINT8 | 27,258,801 | `fcf51f1b230362b28690bb9d1809bf0431f29cad20534e3f589bd7285547f20d` |
| YAMNet FP32 audio | 16,093,603 | `1510041dce24a2e9e84ec546807ac408ae496da6d1ed41bc3ccba649623f8e19` |

These three total 47,011,811 bytes. The standard desktop selection including
Whisper, YuNet and SFace totals 127,525,620 bytes; including the optional
snapshot bundle totals 309,807,588 bytes. These are file sizes, not installed
APK size, phone RAM or performance measurements. The first Android proof does
not need the extra desktop bundles. Review source licenses and redistribution
terms before distributing any weights.

## Supervised phone validation record

An ordinary Android phone can run this replay to check installation and UI;
that does not validate live sensing, physical warning delivery, field
accuracy, or mobility assistance. Use generated or properly licensed and
consented inputs only. Do not commit raw personal audio or biometric data.
Keep testing stationary, away from traffic and other hazards, with a supervisor
and established mobility aids. Stop if the device overheats or operation is
unreliable. Never infer a safe path from an absent warning.

For each session record the commit, APK SHA-256, build variant, phone model,
Android version, fixture and its hash, ambient conditions, screen reader and
output route, battery percentage, power mode, start/end times and all errors.
Record actual observations rather than treating an API success as a perceived
warning. Do not publish personal identifiers or private recordings.

1. On the phone check install, first launch, replay, readable status, failure
   messages and TalkBack focus/order. Check behavior offline (airplane mode),
   with a low battery, after backgrounding/resuming, and after process restart.
   Record failures and whether the diagnostic remains visible and accessible.
2. Record permissions requested, granted and denied. If a future build adds
   capture, explicitly test camera/microphone denial, revocation, disconnect,
   stale samples and recovery, and ensure failure is reported. This replay is
   not a live camera or microphone test.
3. For a future alert-output implementation, synchronize independently labelled
   event onset with an independent recording or observer of actual audible or
   tactile delivery. Record the method and clocks, individual delivered-alert
   latencies, p50/p95 and maximum, and missed deliveries. For example, in a
   stationary setup record both a visible or audible stimulus marking each
   known onset and the phone speaker output on a separate recording device;
   measure the time between each marker and delivered alert in that recording.
   Do not rely on synchronized device clocks unless their offset and drift are
   measured. Software dispatch or vibration API return alone is not proof of
   perception. The current replay cannot measure real-world event-to-delivered-
   alert latency.
4. For a future sensor pipeline, use independently labelled, authorized data
   with known event onset and count missed, false, duplicate and late warnings,
   plus the threshold defining late. Report each class and denominator, and
   compare against desktop outputs. Synthetic replay parity is not recall or
   real-world accuracy.
5. Record start and end battery percentage and elapsed time, charging state,
   screen brightness, workload and idle baseline; repeat sufficiently for a
   meaningful comparison. Record peak process memory using Android Studio
   Profiler or `adb shell dumpsys meminfo org.floodlight.replay` at regular intervals;
   specify metric, interval and peak rather than equating file size with RAM.
   Record thermal status and any throttling or shutdown during a sustained
   run. For example, sample `adb shell dumpsys battery`, `adb shell dumpsys
   thermalservice`, and `adb shell dumpsys meminfo org.floodlight.replay` before, during,
   and after the same timed workload, keeping timestamps and raw units. Phone
   support for these outputs varies. The replay workload does not measure full
   model inference power or RAM.

The APK, actual hardware behavior, screen-reader experience, physical alert
latency, accuracy, battery, thermal behavior and phone memory remain unverified
until separately measured and recorded. See [hardware gates](../../docs/HUMAN_TODO.md),
[safety](../../docs/SAFETY.md), and [mobile port assessment](../../docs/MOBILE_PORT.md).
