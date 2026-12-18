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
