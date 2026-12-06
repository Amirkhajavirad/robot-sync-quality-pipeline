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

## Clock bases (from scripts/inspect_times.py)

log_time starts at about 0.94 s, so it is a relative timeline, not Unix time.

| Stream | In-message timestamp (first message) | What it looks like |
|---|---|---|
| /episode/events | 2026-08-17T18:29:18.087 UTC | wall clock (matches the time in the file name) |
| robot and tool state/command | 399,251.49 s (about 4.62 days) | a counter; looks like an uptime-style clock (my inference) |
| cameras | about 892.3 s (about 14.9 min) | a different counter (my inference) |
| info, dh_parameters | 56,864 ns | placeholder, not a real time |

Facts: for robot and tool topics, in-message timestamp minus log_time is constant
to 0.01 ms (399,250.55 s), so log_time was derived from that clock. For cameras
the difference jitters by about 50-85 ms per camera. File order is not time
order across topics (per topic it is). robot_X/command and tool_X/command carry
identical timestamps.

## What surprised me

I assumed log_time was wall-clock time and the in-message stamp was the same
clock plus a small delay. In fact log_time is a relative timeline, and the
in-message stamps live on three different clocks (wall time, and two counters).

## What this means for the loader (milestone 10)

Read messages sorted by log_time per topic. Use log_time as the shared timeline,
keep each stream's own timestamp as a separate column, and ignore the near-zero
placeholders on static topics. For cameras, judge dropped frames from gaps in
capture timestamps and confirm with the message count. Estimate the camera clock
offset from the data (median of log_time minus capture time) and its drift.

## Milestone 10: loading one real episode

Loaded /robot_left/state (1551 samples, 6 joints), /camera_global_left/image
(233 frames) and 11 events. Parquet round trip was identical. Event names come
from the `event_type` enum: EPISODE_START, SUBTASK_START (5), SUBTASK_END (4),
EPISODE_END. Two SUBTASK_START events share t = 0.000 s, and EPISODE_END is
about 266 ms after the last SUBTASK_END. The event messages also carry
`subtask` and `result` fields that I do not read yet.

### Predictions vs results

| Prediction | Result | Right / wrong |
|---|---|---|
| 1551 joint samples, 233 frames, 11 events | same | Right |
| Parquet round trip identical | identical | Right |
| Quality report: joint count mismatch | expected 1523, got 1551 | Right |
| Quality report: about 5 extra camera frames | 5 more than expected | Right |
| Quality report: no clock readings | no readings recorded | Right |

### Why a probably healthy episode got three issues

- joint (+28): the event window is 7.61 s but the joint stream spans about
  7.71 s (about +20), the real rate is about 201 Hz not 200 (about +8), and n
  intervals mean n+1 messages (+1).
- camera (+5): same three effects at 30 Hz.
- clock: this recording has no wall/monotonic readings at all.

These are false alarms. The report assumes the event window equals the
recording window and the rate equals the nominal rate. Neither holds here.

## Milestone 11: checking real episodes

Method: rates and spans are measured from the timestamps; lost camera frames are
judged by capture timestamps; the camera clock offset is fitted with a standard
error. Four episodes, all from the waste_disposal task, all recorded on 2026-08-17.

### Predictions vs results (my predictions)

| Prediction | Result | Right / wrong |
|---|---|---|
| 0-2 frames missing by capture time | 0, 0, 1, 1 | Right |
| No joint issues | none | Right |
| Drift error bar of several hundred ppm, so no drift warning | error bars 170-317 ppm, but two episodes still flagged (+605, +787 ppm) | Wrong |

### Results per episode

| Episode | Span (s) | Joint Hz | Cam Hz | Missing (arrival) | Missing (capture) | Offset jitter (ms) | Drift (ppm) |
|---|---|---|---|---|---|---|---|
| 103108 | 10.23 | 201.1 | 30.0 | 28 | 0 | 45.8 | -152 +/- 189 |
| 103129 | 12.46 | 201.0 | 30.0 | 49 | 0 | 76.5 | +605 +/- 170 |
| 104311 | 10.15 | 201.1 | 30.0 | 31 | 1 | 64.1 | -139 +/- 195 |
| 112918 | 7.71 | 201.1 | 30.1 | 29 | 1 | 85.6 | +787 +/- 317 |
| 115658 (2026-08-03) | 11.23 | 201.0 | 29.8 | 35 | 2 | 106.4 | -715 +/- 290 (not judged) |

### What I learned

- Counting gaps in arrival time suggested 9-13% lost frames; capture timestamps
  showed 0 or 1 per episode. Arrival time contains transport jitter.
- The two drift warnings are probably false: the sign flips between episodes,
  the values are far above what two crystals normally differ by, and the error
  bar assumes independent noise while the real jitter comes in bursts. The report
  now refuses to judge drift on recordings shorter than 60 s.
- The joint line reported "912 messages could be missing" while the count matched
  201 Hz: stamps are bursty, so counting gaps over-counts. Joint now reports stalls only.
- Camera offsets (capture - log_time) are in milliseconds: about 5,890 s, 5,912 s,
  6,613 s and 891 s. I first misread them as seconds and wrongly withdrew the idea
  that the camera stamps are a running counter. Cross-check: the difference between
  two episodes' offsets matches the gap between their file-name start times
  (21.37 s vs 21 s; 701.77 s vs 702 s), and the implied counter start is the same
  for three episodes (08:52:57.4-57.7). Episode 112918 implies a different start
  (11:14:26.6), so the counter was restarted between recordings. I can say the
  camera clock is a continuous counter; I cannot tell from this data whether it is
  system uptime or time since the camera driver started.