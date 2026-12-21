# Privacy

The hazard runtime processes camera frames and microphone windows in memory.
It does not record raw camera or microphone data. Debug recording and biometric
enrollment are outside Wave 1. Offline commands block Python DNS and outbound
socket operations. ONNX Runtime telemetry is disabled before model sessions
open. Native dependency traffic has not been audited at the OS level.

Model downloads require `floodlight models pull`, use pinned HTTPS URLs and
approved hosts, and verify size and SHA-256 before atomic installation. No
downloaded code is executed. Generated video and audio for the demonstration
are contained in a temporary directory. The application stores local diagnostic
logs and explicit timing reports. Logs omit sensor data, identity, credentials,
location and route records. Future routing must independently verify provider
terms before storing responses.

## Phase 2

Recognition defaults off. In an enabled session the assistant keeps a recent
frame, optional push-to-talk windows, candidate probes and responses in memory.
It stores only consented names and normalized vectors in the versioned Fernet
file people.enc under the per-user application data directory. A random salt
and scrypt derive the key from an OS keyring secret or explicit passphrase.
Loss of that key prevents recovery. Unknown probes are never enrolled
automatically. Forget replaces the encrypted store. Existing sessions can
retain old data until closed. Filesystem history, SSD wear leveling and backups
prevent a guarantee of forensic erasure.

The local speech subprocess receives text through a pipe. Tesseract receives
image bytes through a pipe. Displayed names, OCR and route responses are
sensitive. Terminal scrollback, command arguments, shell history, audio output,
OS services and external binaries are outside the application log controls.
Offline Python socket checks allow local Unix domain connections for keyrings.
Native traffic remains unaudited. Online mode allows the chosen map provider
to receive queries, location and route endpoints, including reroute requests.
No map credentials, coordinates, transcript, identity or text recognition
results belong in diagnostic logs. Keep private GPX and route files outside Git.

## Optional snapshot requests

With `--multimodal` enabled only an explicit request sends a resized frame
to a local model process through a pipe. It receives a fixed question and
no transcript or location. The child uses the Python offline guard and
disables ONNX Runtime telemetry before inference. No camera image is
written to disk by this feature. It returns a permitted object word or an
empty answer on success. Results can be visible in the terminal or heard
nearby. The development probe prints raw responses only for generated
images. Keep private inputs out of that probe.

## Builds and offline measurements

The wheel and Windows test artifact contain application code, configuration
and manifests. Model files are installed separately in the per-user cache.
One-file execution extracts libraries to temporary storage. The CI workflow
uses generated examples and lists the files retained for project testing.
It does not upload a developer's checkout, caches, sensor streams or reports.

Keep private datasets outside Git. The offline evaluator reads local files
and writes aggregate scores, hashes, timing and system metadata. A dataset
hash can link two runs to the same inputs. Treat reports as sensitive and
inspect them before sharing. Use `reports/local-*.json` for local checks in
a checkout. Git ignores these filenames, which does not encrypt them.
Deleting an executable or uninstalling pipx leaves separate model caches,
logs and user data in place. See [enrollment and deletion](WAVE_2.md).
