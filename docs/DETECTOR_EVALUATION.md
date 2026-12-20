# Comparing the lightweight detectors

This is an offline developer exercise. There is no camera, microphone,
navigation or alert output. Explicitly install both pinned models once.

```sh
uv sync --locked
uv run --locked floodlight models pull --id detector
uv run --locked floodlight models pull --id tiny
uv run --offline --locked python examples/evaluate_detector.py
```

The default set is two color variants of the same generated chair and one
seeded noise image. The labels are based on the drawing coordinates. These
are development fixtures only. The noise image checks for detections on a
negative control. It cannot estimate a real false alert rate.

For local evaluation use a JSON array of frames. The example below illustrates
the schema with normalized coordinates, measured from the top left. Supply
your own verified labels. Include all supported classes visible in each image.
An empty objects list means a labeled negative.

```json
[
  {"image":"scene1.jpg","objects":[{"label":"chair","xyxy":[0.1,0.2,0.6,0.9]}]},
  {"image":"scene2.png","objects":[]}
]
```

```sh
uv run --offline --locked python examples/evaluate_detector.py --labels /private/labels.json
```

Keep authorized images in the labels directory, outside the repository.
Keep reports private too. Check the supported labels in
[floodlight/models/coco.yaml](../floodlight/models/coco.yaml).
Split by recording session and location before tuning. Freeze labels and
thresholds before evaluating held-out scenes. Exact duplicates are rejected,
near duplicates require manual review. Include seated people, chairs at the
sides, occlusions, crowded rooms, poor lighting and hard negative examples.

The scorer matches each prediction in descending score order to at most one
unmatched same-class label at IoU ≥ 0.5. Duplicate predictions count as false
positives. Undefined precision or recall is null. One untimed inference per
image supplies the predictions, followed by ten timed calls by default.
Timing includes detector preprocessing, inference and decoding. It excludes
capture, depth, tracking, audio and alert delivery. Reported file sizes exclude
runtime memory. CPU branding may be unavailable on a hosted runner.
See [the generated report](../reports/detector-development.json).
