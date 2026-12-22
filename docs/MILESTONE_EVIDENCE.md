# Perception and desktop evaluation checklist

This checklist reconciles the IDs in `work.md`, `SPEC.md`, `PROGRESS.md`,
`CAPABILITIES.md`, `BLOCKERS.md`, `HUMAN_TODO.md`, and `MOBILE_PORT.md`.
The original brief's fusion and traffic-light suggestions are superseded by
`SPEC.md`: temporal coincidence is not source association; signal colors
remain diagnostic, never crossing guidance. Floodlight supplements a cane or
guide dog. No unsupervised or road testing is authorized here.

## Evidence and state at handoff

- **Implemented and exercised:** main `558cabcc1717ab56c2f2be41d47152a6b5b4dc4f4150081e506095843493ab2e`,
  containing desktop work across M0–M13 with the gaps below. The prior handoff reports 171
  local tests; [main CI](https://github.com/Vedant-Sood/floodlights/actions/runs/50774697819)
  succeeded. Generated results and past device gaps are in `PERFORMANCE.md`
  and `CAPABILITIES.md`; those runs do not validate the current work.
- **Ready for review:** [draft desktop PR #5](https://github.com/Vedant-Sood/floodlights/pull/5),
  head `23ee83036152d37e6c02c5f11444dbd62111268b837f826cfbb673ed65b90791`.
  Its [push run](https://github.com/Vedant-Sood/floodlights/actions/runs/50878871165)
  and [PR run](https://github.com/Vedant-Sood/floodlights/actions/runs/50878881346)
  passed four Linux/Windows jobs. Installed replay and soak ran on the push;
  the hosted soaks were degraded, not healthy-device evidence. It is unmerged.
- **Implemented and exercised, phone prototype:** Android head
  `0ff3a9a6203b6ac1156ffdd6949f74417c2872700d66d73c830ed6d4fd3909e1`
  passed [installed Android 15 emulator replay](https://github.com/Vedant-Sood/floodlights/actions/runs/50878309995).
  Live sensing and hazard inference are absent. It is a separate branch.
- **Held for execution review:** perception patch `ce83944`, saved as
  `floodlight-perception-ce83944.patch` in the user's saved files
  (`libfile_5b1a6e69b7588191ac31b836bcc462bd`, SHA-256
  `39491d6b01c632b9d67134fa282315ccd804182b048bbae669d74cd30adc412e`).
  Its handoff reports six focused simulated tests; a full result and
  model-backed paired replay are not established. See `TELEMETRY_REVIEW.md`.

The following are acceptance requirements, not claims that milestones have
passed. Record revision, configuration, OS, Python/runtime, model hashes,
input provenance, independent labels, exclusions and each actual result.

## Dependencies and gates

### M3 — runtime; depends on M0–M2

- [x] Registry, checksums, download validation, provider fallback and fakes
  are implemented and have historical synthetic tests (`test_model_runtime.py`).
- [ ] Review the telemetry-free execution boundary, including native and child
  processes, before affected actual entry-point, full-suite or CI runs.
- [ ] On each target OS, verify cached artifact hashes, missing/corrupt model
  errors, provider choice/fallback, controlled shutdown and no external egress
  under the reviewed path. Preserve the FP32 detector and existing guards.

### M3.5 — integrated CLI; depends on M3 and I/O/output

- [x] Historical generated replay exercised the real model, worker and
  software-dispatch path. This is not acoustic delivery evidence.
- [ ] Exercise the actual installed and source entry points at the exact head
  after telemetry review; capture input, freshness, dispatch, failure and
  shutdown evidence without interpreting a missing alert as a clear path.
- [ ] Verify actual output and device-loss recovery on supervised target setups.

### M4 — vision; depends on M3.5 and M11 freshness

- [x] Detection, tracker, bearing, guarded distance/TTC, persistent central
  cues and diagnostic-only signal handling exist and have generated tests.
- [ ] Compare frozen, session-disjoint labels for chair, seated person, off-path,
  overlap, occlusion, darkness, motion, partial boxes and negatives; report
  per-class misses, timely/late matches, duplicates, false warnings and
  uncertainty. Do not tune thresholds on generated drawings.
- [ ] Review source calibration and metric validity on target devices; test
  camera obstruction, loss, recovery and stale results. No field claim follows
  from the synthetic fixtures.

### M5 — terrain; depends on M3.5, M4 overlap and M11

- [x] Relative-depth heuristics, persistence and overlap filtering have
  generated positive and negative checks. Relative inverse depth is not metres.
- [ ] Exercise flat, discontinuity, stair-like, overhead, central near and
  occluded examples; label temporal misses, false and duplicate warnings,
  suspension and unavailable intervals. Check late/degraded output under load.
- [ ] Validate with separately labelled, consented controlled inputs and the
  actual mounting/hardware; maintain unknown metric distance where unsupported.

### M6 — audio and fusion; depends on M3.5 and M11

- [x] Audio windows, persistence and independent visual/audio alerts are
  implemented. Directional association has deterministic checks.
- [ ] Compare identical camera inputs and frozen labels with/without ambiguous
  tone, pulse, chirp, noise and silence. Mark misses, duplicates, late alerts,
  false alerts and unavailable periods separately; a silent stimulus is not
  proof of device failure or continuous sensor availability.
- [ ] On target equipment measure sound-event-to-audible onset and fault
  recovery. Preserve unknown mono bearing and require independent association
  evidence; temporal proximity alone must never escalate a visual track.

### M10 — optional snapshot; depends on M7 command path and M3/M11

- [x] Opt-in, restricted noun output, timeout, cancellation, expiry and hazard
  separation have historical generated/fake-adapter checks. The held patch
  reports two additional simulated contention tests.
- [ ] After telemetry review, exercise the real installed CLI and worker under
  concurrent camera, depth, audio and typed/voice work; test overload,
  cancellation, supersession, expiry, recovery and critical alert independence.
  Record accepted and unavailable work, process-tree memory and acoustic
  delivery. Keep current suspension, expiry and urgency guards.
- [ ] Conduct supervised accessibility and device checks only with explicit
  consent; no participant outreach is authorized by this checklist.

### M12 — desktop evaluation; depends on M3–M6, M10 optional and M11

- [x] Existing evaluator scores one-to-one software dispatch, late events,
  misses, duplicates and degraded negatives; the earlier generated benchmark
  missed the fresh-FPS goal on a constrained host. No target is established.
- [ ] Complete the paired-fixture comparison through the actual `floodlight eval`
  entry point once the reviewed telemetry-free path is available. Verify
  input identity, matching rules, report integrity and unavailable coverage.
  Per-scenario health flags do not measure continuous fresh-result coverage.
- [ ] Freeze representative, consented and licensed session/subject/location
  splits and independently labelled onset/deadline/severity before selection.
  Keep private recordings, labels, hashes and reports outside Git. Report sample
  counts, uncertainty, all exclusions, and source/target separation.
- [ ] On target hardware measure all goals below, under concurrent ordinary
  workload with independent physical acoustic onset and whole process-tree
  memory. Record missed, unavailable and degraded periods; never extrapolate
  from generated fixtures or software dispatch to field accuracy or audibility.

| Goal, not a verified result | Required measurement |
| --- | --- |
| At least 10 fresh vision results/s | Accepted fresh results over active capture time, under concurrent depth and sound |
| Critical p95 at most 300 ms | Independently labelled visual onset to physical sound, including preemption |
| Sound p95 at most 1.2 s | Independently labelled sound onset to physical output, by sound category |
| Peak RAM at most 1.5 GB | Whole process tree with ordinary features, target OS and peak workload |
| Critical recall at least 95% | Frozen independent critical labels, timely matches, misses and uncertainty |
| False warnings at most 2/min | Independently labelled usable negative time; report degraded time separately |

M11 robustness and M13 packaging/accessibility are dependencies, not completed
hardware gates. `MOBILE_PORT.md` identifies separate phone lifecycle, timing,
permission and model-parity requirements. Existing Android emulator replay
does not satisfy those requirements. See `HUMAN_TODO.md` and `BLOCKERS.md`.
