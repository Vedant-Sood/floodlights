# Needs a human

- [x] Verify GitHub's Linux and Windows matrix. [Run](https://github.com/Vedant-Sood/floodlights/actions/runs/50270461084)
- [ ] Record and label consented real walking clips for later evaluation.
- [ ] Test announcements and controls with blind and low-vision users.
- [ ] Configure Google Maps Platform when online directions are implemented.
- [ ] Measure alert-to-earcon latency with real audio output on Windows and Linux.
- [ ] Benchmark the hazard loop and validate recall and false alert rates on the reference laptop.
- [ ] Check license provenance for the Windows-only pypiwin32 metadata shim, whose published package declares UNKNOWN.

## Phase 2 controlled checks

- Test audio output, interruption, sensor recovery, screen readers and microphone commands on both target desktops before supervised trials.
- Check keyring behavior and consent, including incorrect matches and deletion, using expressly authorized inputs only.
- Review map provider terms and costs, then test walking responses and GPS drift with an authorized account and a supervised stationary setup.

## M12 measurements

- Obtain explicit consent and a supervised stationary setup. Record paired
  constant-frame-rate video and 16 kHz audio on one clock. Keep subjects,
  sessions and locations disjoint across development, calibration and
  held-out evaluation. Store outside the repository.
- Independently label onset, warning deadline, severity and where possible
  closest approach and geometry. Freeze labels before selection. Include
  controlled negative clips, obstructions, camera loss and difficult scenes
  from EVALUATION.md. Align an independent microphone with physical event
  onset and actual speaker output to measure delivered latency.
- Static calibration needs authorized representative calibration clips.
  Never calibrate or approve model precision using the generated fixtures.
