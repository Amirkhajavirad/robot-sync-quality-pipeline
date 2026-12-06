# Real data notes: one Amplibotics episode

Dataset: Amplibotics samples (MIT licensed), task `waste_disposal`.
File: hordr_20260817_112918_59eacc0f-7baf-43bf-95e0-7be0ca247685.mcap
The file is not committed (data/ is in .gitignore).

## Predictions (written BEFORE running the inspection script)

1. State topic rate: about 195-200 Hz, median gap about 5 ms. The dataset
   description says 200 Hz, but a recorder rarely hits the nominal rate exactly.
2. Command topic rate: similar to state, about 200 Hz.
3. Camera topics: about 30 messages per second, median gap about 33 ms.
   Compressed video may arrive in uneven bursts, so I expect the largest
   gap to be several times the median.
4. log_time minus payload timestamp: positive (the recorder sees a message
   after it was stamped), median a few milliseconds, with a few much larger
   values. If it is negative, the two clocks are not the same clock.
5. Backward time steps in file order, per topic: 0.
6. Duplicate log_time values: 0 for state and command, maybe a few for cameras.
7. Topics that appear only once (tf_static, tf, episode events, calibration):
   exactly 1 message, so no rate can be computed for them.

## Results (filled in AFTER running)

| Topic | Messages | Rate (Hz) | Median gap (ms) | Max gap (ms) | Backward | Duplicates | log - payload median (ms) |
|---|---|---|---|---|---|---|---|
| /camera_global_left/image | 233 | 30.1 | 32.23 | 68.53 | 0 | 0 | -891,398.83 |
| /camera_global_right/image | 232 | 30.1 | 32.56 | 67.95 | 0 | 0 | -891,415.09 |
| /camera_wrist_left/image | 232 | 30.1 | 33.61 | 66.97 | 0 | 0 | -891,412.63 |
| /camera_wrist_right/image | 233 | 30.2 | 32.34 | 69.53 | 0 | 0 | -891,423.00 |
| /robot_left/state | 1551 | 201.1 | 4.26 | 17.23 | 0 | 0 | -399,250,550.55 |
| /robot_right/state | 1550 | 201.1 | 4.23 | 15.66 | 0 | 0 | -399,250,550.55 |
| /tool_left/state | 1550 | 201.1 | 4.29 | 16.81 | 0 | 0 | -399,250,550.55 |
| /tool_right/state | 1551 | 201.1 | 4.38 | 16.06 | 0 | 0 | -399,250,550.55 |
| /robot_left/command | 1600 | 207.5 | 4.21 | 23.91 | 0 | 0 | -399,250,550.55 |
| /robot_right/command | 1587 | 206.2 | 4.34 | 22.19 | 0 | 0 | -399,250,550.55 |
| /tool_left/command | 1600 | 207.5 | 4.21 | 23.91 | 0 | 0 | -399,250,550.55 |
| /tool_right/command | 1587 | 206.2 | 4.34 | 22.19 | 0 | 0 | -399,250,550.55 |
| /tf | 3101 | 402.1 | 2.12 | 11.63 | 0 | 0 | (no timestamp field) |
| /episode/events | 11 | 1.3 | 134.41 | 2452.95 | 0 | 0 | -1,786,991,358,103.74 |

One message each: 4 x camera extrinsics, 4 x camera info, 2 x dh_parameters,
2 x tool info, /tf_static.

## Prediction check

| # | Prediction | Result | Right / wrong |
|---|---|---|---|
| 1 | State 195-200 Hz, median gap about 5 ms | 201.1 Hz, median 4.2-4.4 ms | Wrong (slightly above nominal, gaps shorter) |
| 2 | Command about 200 Hz, like state | 206-207 Hz, differs from state and between arms | Wrong |
| 3 | Camera about 30 Hz, median about 33 ms, max several times median | 30.1 Hz, median 32-34 ms, max only about 2x median | Mostly right, max gap smaller than expected |
| 4 | log - payload positive, a few ms | Negative and huge: -891 s cameras, -399,250 s robot, -1.79e9 s events | Completely wrong |
| 5 | 0 backward steps | 0 everywhere | Right |
| 6 | 0 duplicates for state and command, maybe a few for cameras | 0 everywhere | Right |
| 7 | tf, events and calibration topics have exactly 1 message | Right for calibration, info, extrinsics, dh_parameters, tf_static. /tf has 3101 and /episode/events has 11 | Half wrong (I misread the "Count" column of the dataset card) |

## What surprised me

The timestamps inside the messages are not on the recorder's clock at all.
Cameras are about 15 minutes off, robot state and commands about 4.6 days off,
and events about 57 years off. For state and commands the offset is exactly
constant, so those stamps are probably derived from log_time plus a fixed
shift. Also, commands run faster than state (207 vs 201 Hz), and the camera
max gap is about two frame periods even though the message count matches
30 Hz exactly.

## What this means for the loader (milestone 10)

Use log_time as the one common clock to align streams, and keep the in-message
timestamps as separate data to investigate. Do not assume nominal rates or a
frame counter: estimate rates from the data, and judge camera gaps together
with the total message count, otherwise normal jitter looks like dropped frames.


