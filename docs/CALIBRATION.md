# Camera calibration

Run `uv run floodlight calibrate --write-profile camera.yaml` to create a
profile from the configured field of view. The generated file is approximate.
It is suitable for approximate directional cues and object-size intervals.

To use measured intrinsics, calibrate the actual camera and resolution with a
checkerboard or other measured target using an independent calibration utility.
Record fx, fy, cx, cy, lens distortion if measured, and the calibration source.
With the camera attached, measure its height, downward pitch and roll. Update
the profile and set the corresponding values in the application configuration.
Set `quality: calibrated` only after validating the measurements. Enable
`flat_ground_confirmed` only when the intended environment has a suitable flat
ground plane and the contact point can be interpreted as the bottom of the
detected object.

Run `uv run floodlight calibrate --config path/to/config.yaml --validate-profile camera.yaml`.
Set `camera.calibration_profile` to the profile path. A mismatch in camera ID,
frame dimensions, or configured mount invalidates the measured profile and
suppresses collision inference until suitable conditions are restored. A change
to a physical mount requires the operator to update or invalidate the profile.
The app cannot independently detect every physical remounting or slope.

Object size estimates use population intervals. The ground estimate excludes
the horizon, clipped contact points, and unstable camera frames. Contradictory
estimates are discarded. Relative depth never enters the metric distance
calculation. Precise claims require measured intrinsics, observed geometry
and sufficient agreement. Calibration and distance accuracy require supervised
field verification.
