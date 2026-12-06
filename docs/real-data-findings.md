# What real robot timestamps looked like

This is a write-up of what I measured when I pointed my timestamp checks at real
recordings. It covers five episodes from the public Amplibotics samples dataset
(MIT license): four from the `waste_disposal` task recorded on 2026-08-17 and one
recorded on 2026-08-03. Everything below is about these five files. The raw
recordings are not in the repository.

## Summary

- My synthetic quality report raised three issues on the first real episode. All
  three came from assumptions the report made, not from problems in the data.
- Joint state runs at about 201 Hz, not 200 Hz, with no stall in any episode.
- Counting lost camera frames from arrival time suggested 28 to 49 missing
  frames per episode. The camera's capture timestamps show 0 to 2.
- The camera stamps its frames on a clock of its own that behaves like a
  continuous counter, not reset between recordings.
- Clock drift could not be judged on episodes of 8 to 12 seconds, and two of my
  own earlier conclusions were wrong.

## Setup

MCAP files with protobuf messages, read with the `mcap` library. For each
episode I load one joint topic and one camera topic plus the event topic. The
recorder's `log_time` is a relative timeline starting near 1 s, so it is used to
line the streams up. Each stream also carries its own timestamp inside the
message, and these are on different clocks: events on UTC wall time, robot
state on one counter, cameras on another, and static topics on a near-zero
placeholder.

## Results

| Episode | Span (s) | Joint Hz | Camera Hz | Missing (arrival) | Missing (capture) | Offset jitter (ms) | Drift (ppm) |
|---|---|---|---|---|---|---|---|
| 2026-08-03 11:56 | 11.23 | 201.0 | 29.8 | 35 | 2 | 106.4 | -715 +/- 290 |
| 2026-08-17 10:31:08 | 10.23 | 201.1 | 30.0 | 28 | 0 | 45.8 | -152 +/- 189 |
| 2026-08-17 10:31:29 | 12.46 | 201.0 | 30.0 | 49 | 0 | 76.5 | +605 +/- 170 |
| 2026-08-17 10:43:11 | 10.15 | 201.1 | 30.0 | 31 | 1 | 64.1 | -139 +/- 195 |
| 2026-08-17 11:29:18 | 7.71 | 201.1 | 30.1 | 29 | 1 | 85.6 | +787 +/- 317 |

Drift is shown but not judged, because every episode is shorter than 60 s.

## Findings

**1. The report's assumptions failed, not the data.** The synthetic report
assumed exact nominal rates, a camera frame counter and an episode window
defined by task events. None of these hold for the real files, so its output was
wrong in three places. The fix was a separate report that measures instead of
assuming.

**2. Arrival time is the wrong place to look for lost frames.** Frames arrive
late and then in bursts. A gap in arrival time looks like loss, but the frames
are there with normal capture times. Judged on capture time, the five episodes
lose 2, 0, 0, 1 and 1 frames. In one episode the lost frame is the first one,
and in another there are two single losses two frames apart (after frames 176 and 178). This is exactly
the case a time-gap check cannot separate from lateness.

**3. Joint timing is steady but bursty.** The measured rate is about 0.5 percent
above the nominal 200 Hz in every episode, and the largest gap is at most 5.5
times the median. The mean gap is longer than the median because the stamps come
in bursts. Counting "gaps that could hold lost samples" on this stream gave 912
of 2058, which was meaningless, so the report shows stalls only.

**4. The camera clock is a continuous counter.** The camera's capture timestamps
minus the recording timeline give an offset of about 5,900 s for three episodes
recorded within 12 minutes, and 890 s for a later one. The difference between
two episodes' offsets matches the gap between their start times (21.4 s against
21 s, 701.8 s against 702 s), and the counter's implied zero is the same for
three episodes to within 0.4 s. The fourth shows a restart. I cannot say from the
data whether this counter is system uptime or time since the driver started.

**5. Short recordings cannot prove drift.** The drift estimates are -715,
-152, +605, -139 and +787 ppm, with error bars of 170 to 320 ppm. The sign
changes between episodes and the values are far above what two crystals normally
differ by. My error bar assumes independent noise, and real latency noise is
bursty, so it is too small. I treat these numbers as unjudged.

## Mistakes I made on the way

- I assumed `log_time` was a wall clock and read the offsets as "days off". It
  is a relative timeline.
- My first drift check flagged two of four episodes. Its tests used independent
  noise, which is why they passed.
- I read the camera offsets (printed in milliseconds) as seconds, wrongly
  withdrew the "continuous counter" idea, and had to restore it once I
  checked the numbers against the file names.

## What I did not do

- I did not test the detectors against known faults in real recordings.
- I did not look at long recordings, other tasks beyond the first four, or other
  robots.
- The thin MCAP reader layer is checked by hand, not by automated tests.
- None of the thresholds were tuned on this data.

## Next steps I would take

Record or find a long episode (several minutes) to see whether the drift check
gives a stable answer. Add a recording with a known injected frame loss, to test
the capture-gap check against ground truth. Test the reader layer with a small
generated MCAP file.
