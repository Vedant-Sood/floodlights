# Evaluation

Tier A consists of independent deterministic geometry, state machine,
preprocessing, generated replay and fault-injection tests. Tier B exercises
the packaged model adapters using actual downloaded weights and ONNX Runtime
with separately generated inputs. Tier C requires consented, independently
labeled held-out clips, supervised trials and hardware verification. Tier C is
NOT EVALUATED.

Separate recording sessions and locations between development, calibration and
held-out validation. Freeze labels and matching rules before selecting
thresholds. Use one-to-one matching and mark alerts late after the useful
intervention window. Record warning lead time relative to closest approach and
missed critical events alongside per-category precision and recall, false alerts
per minute, duplicates, severity, directional and distance error, and acoustic
latency. Report uncertainty intervals with adequate samples. Keep each tier's
results independent.

Required field coverage includes lighting transitions, bad weather, reflections,
crowds, occlusion, curbs, steps, platform edges, poles, wires, glass, overhead
objects, quiet vehicles, parked and moving traffic, camera shake, changing
mounts, hardware faults, music and environmental noise. These real scenarios
have not been evaluated. See `reports/` for small generated-workload timings,
CPU provider and lockfile metadata.
