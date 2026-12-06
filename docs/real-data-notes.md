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
| (one row per topic) | | | | | | | |

## Prediction check

| # | Prediction | Result | Right / wrong |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |
| 4 | | | |
| 5 | | | |
| 6 | | | |
| 7 | | | |

## What surprised me



## What this means for the loader 

