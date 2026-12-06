# Decision log

Choices made while building this project, with the trade-off of each.
Entries keep their original numbers; "resolved" marks a limitation that a later
entry fixed, and "revised" marks an entry whose first version turned out to be
wrong or incomplete.

## Time and data model

- **D-001** Timestamps are `int` nanoseconds, not floats. A 64-bit float cannot
  represent epoch nanoseconds exactly (about 256 ns resolution at that size).
  Cost: less readable, converted to seconds only for display.
- **D-002** Time is injected into the simulator (`start_ns`), never read from
  the real clock. Tests are deterministic and faults can be injected on purpose.
  Cost: the simulator does not model a real clock.
- **D-003** `src/` layout with an editable install, so imports come from the
  installed package and not from the current folder.
- **D-004** Samples are frozen dataclasses and positions are tuples, so data
  cannot change after capture. Cost: changing a sample means building a new one.
- **D-005** Sample counts use `round()`, not `int()`: `2.3 * 100` is
  `229.99999999999997` in floating point and would drop a sample.
- **D-006** Each timestamp is computed from the start (`start + i * 1e9 // rate`)
  instead of adding a rounded period, which creates artificial drift at rates
  like 30 Hz. Cost: spacing between samples can vary by 1 ns.
- **D-007** The repository is public and contains only synthetic code and data.
- **D-008** Invalid input (rate <= 0, negative duration) raises `ValueError`
  immediately instead of producing meaningless output.

## Streams and episodes

- **D-009** One dataclass per stream instead of a generic sample type: clearer
  types and earlier errors. Cost: more classes.
- **D-010** The camera stream stores `frame_idx` only, not pixels. Timing is what
  is being checked and images would only add size.
- **D-011** In clean data all streams start at the same `start_ns`. Start skew
  is checked by the quality report (resolved by D-036).
- **D-012** One shared timing helper so every stream uses the same formula.
- **D-013** Event seed is `seed + 1`, so events are independent of joint noise.
- **D-014** Events always follow the same order and only their times are random.
  Easy to test, less variety.

## Storage

- **D-015** Parquet for storage: works well with data-analysis tools. MCAP fits
  robot logs better and could be added as a second writer.
- **D-016** One folder per episode, one Parquet file per stream, because each
  stream has its own shape.
- **D-017** `t_ns` is stored as `int64`, so nanoseconds are never converted to
  floats on disk. Cost: limit around the year 2262.
- **D-018** `meta.json` is written last and removed first, so its absence means
  the write did not finish. Cost: does not protect against corruption after the
  write; a stronger version would write to a temporary folder and rename it.
- **D-019** `schema_version` in `meta.json`, so a format change fails loudly.
- **D-020** `pyarrow` is a normal dependency; `pytest` is a dev extra.

## Dropped-frame detection

- **D-021** Drops are found from the camera's own `frame_idx` counter, not from
  time gaps alone. A counter jump is certain; a time gap may only be lateness.
- **D-022** `drop_frames` renumbers `seq` but keeps `frame_idx` and times,
  because a receiver never counts frames it never saw.
- **D-023** Consecutive lost frames are one gap with a count (usually one event).
- **D-024** Duplicate or backwards counters are counted separately and are not
  treated as drops. The detector does not crash on bad data.
- **D-025** Frames lost at the start or end are invisible to the counter
  (resolved by D-036).
- **D-026** Fault injection and detection live in separate modules, so a
  detector never depends on the code that creates faults.

## Clock jump and drift

- **D-027** `ClockSample` is its own periodic stream reading both clocks at the
  same moment. Joint and camera models stay unchanged.
- **D-028** The monotonic clock is the reference. A jump or drift is a change in
  `wall - monotonic` between neighbouring readings.
- **D-029** Default jump threshold is 50 ms and configurable. A smaller step is
  absorbed into the drift estimate (documented by a test).
- **D-030** Jumps are left out of the drift estimate so they do not distort it.
- **D-031** If the monotonic clock goes backwards, the analysis raises
  `ValueError`: the reference is broken and any result would be meaningless.
- **D-032** An injected jump persists for later samples (like a real NTP step).
  Drift must be injected before jumps (documented in the docstring).
- **D-033** Drift is reported in ppm, the standard comparable unit.
- **D-034** The simulated monotonic clock starts at an arbitrary non-zero value,
  so a detector cannot pass by comparing the two clocks' absolute values.

## Quality report

- **D-035** `Episode` has a clock stream (default empty so older code still
  works). `schema_version` is 2 and version 1 is not read, because there is no
  real data yet.
- **D-036** The episode window is first to last task event, and expected counts
  come from window times nominal rate. This resolves D-025 and D-011.
- **D-037** Nominal rates are passed to the report, not stored in the recording.
  Wrong rates cause false alarms; storing them in `meta.json` is a future
  improvement.
- **D-038** The report turns detector failures (a broken monotonic clock) into
  issues, because a report must always be produced.
- **D-039** Issues are plain strings and `ok` means there are none. There are no
  severity levels yet, which keeps the rules simple.
- **D-040** Default limits (100 ppm drift, 50 ms start skew) are placeholders to
  tune on real recordings.
- **D-041** Report data (`QualityReport`) and text formatting (`format_report`)
  are separate.
- **D-042** The plan changed: the original milestone 6 was split into the quality
  report and the replay/CLI work, giving 8 milestones in total.

## Replay and command line

- **D-043** Replay merges streams with `heapq.merge` and assumes each stream is
  already sorted. Ties go to event, then camera, then joint. Clock readings are
  left out because their wall time may be wrong.
- **D-044** `sleep` and `emit` are parameters, so tests check the pauses that
  were requested instead of waiting for them (same idea as D-002).
- **D-045** Pauses are measured between neighbouring lines, not against a start
  time. Fine for viewing; small errors can add up in a long replay.
- **D-046** Times are relative to the start of the whole episode, even when
  streams are filtered, so a late stream looks late.
- **D-047** `report` exits with 0 (clean), 1 (issues) or 2 (error) so scripts and
  CI can use it. User errors print `error: ...`, not a traceback.
- **D-048** Text and JSON output come from the same `QualityReport`.
- **D-049** `generate` injects faults with the same injectors the tests use. Bad
  fault arguments are rejected before anything is written.
- **D-050** `generate` keeps rates and start time fixed to keep the CLI small.
  The simulator is fully configurable from Python.
- **D-051** The tool runs as `robosync` and as `python -m robosync`.

## CI and presentation

- **D-052** CI runs on Ubuntu and Windows (development happens on Windows, many
  robotics targets are Linux) with Python 3.10 (the declared minimum) and 3.13.
- **D-053** CI also smoke-tests the CLI and requires exit code 1 for a damaged
  episode, so the exit-code contract is tested end to end.
- **D-054** GitHub Actions are pinned to major version tags (`@v6`), not commit
  hashes. Easier to maintain; a stricter setup would pin hashes.
- **D-055** The demo GIF is a recording of a real run of `scripts/demo.ps1`, not
  a generated picture.
- **D-056** The README has an explicit Limitations section, so nobody has to
  guess what has and has not been tested.

## Real data: scope and setup

- **D-057** Rule change: the project may use public data with a checked license,
  in addition to synthetic data. Data from my workplace is never used. Cost: the
  repository's first promise ("all data is synthetic") had to be reworded.
- **D-058** The public data is the Amplibotics samples dataset (MIT license, MCAP
  files with protobuf messages). I started with one or two small episodes and
  later used five. Cost: a gated dataset, so others must request access.
- **D-059** Real recordings are not committed. The repository stays small and
  there is no question about redistribution. Cost: results cannot be reproduced
  without downloading the files.
- **D-060** I inspect the files and write down predictions before writing the
  loader, so the loader follows what the data is, not what I expected.
- **D-061** Development moved to a Python 3.13 environment because a dependency
  (`lz4`) had no wheel for Python 3.15. The declared minimum stays 3.10.

## Real data: loading

- **D-062** (revised) Streams are aligned on the recorder's `log_time`, and each
  stream's own payload timestamp is kept separately. First version assumed
  `log_time` was a wall clock; it is a relative timeline that starts near 1 s.
- **D-063** Stream rates are estimated from the timestamps, not assumed.
- **D-064** (refined by D-075) Camera drops are found from gaps in capture
  time and counted from the gap size, because the camera has no frame counter.
- **D-065** Static topics carry near-zero placeholder timestamps (about 57
  microseconds). They are ignored for timing.
- **D-066** The loader has two layers: a thin MCAP reader and a pure function,
  `build_recording`, that turns plain records into an episode. The second layer
  is tested with fake records. Cost: the thin layer is not tested automatically
  (see D-070).
- **D-067** One joint topic and one camera topic per load, chosen by name with
  defaults. Cost: multi-arm and multi-camera episodes need several loads.
- **D-068** `frame_idx` is arrival order, because the real camera has no
  counter, and the camera's capture time is kept in `camera_capture_ns`. Cost:
  counter-based drop detection cannot see drops in real data.
- **D-069** MCAP support is an optional extra (`pip install -e ".[dev,mcap]"`)
  and is imported only when a file is read. CI installs only `dev`.
- **D-070** The MCAP reader layer is checked by hand on real files, not by
  automated tests. Cost: a change to the `mcap` library or the message fields
  would not be caught by CI.
- **D-071** The first quality report run on real data raised three issues. All
  three came from the report's assumptions, not from the data. They are a
  finding, not a bug fix target for the synthetic report.
- **D-072** The event name is read from the `event_type` enum when there is no
  text label.

## Real data: timing report

- **D-073** Real recordings have their own report type (`RealReport`) instead of
  loosening the synthetic checks. Cost: two reports to maintain.
- **D-074** Rates and spans are measured from the timestamps. A nominal rate is
  optional and is compared with a 5 percent tolerance.
- **D-075** Lost camera frames are judged on capture timestamps. Gaps in arrival
  time are shown but are not issues, because late-then-catch-up bursts look like
  loss. On five episodes arrival time suggested 28 to 49 missing frames, capture
  time 0 to 2.
- **D-076** The joint stream has no independent timestamp, so it is checked only
  for stalls (a gap over 10 times the median) and for a wrong rate.
- **D-077** Camera clock drift comes from a least-squares fit of the offset
  against time, with a standard error. A drift issue needs `|drift| - 2 x error`
  above 100 ppm.
- **D-078** The real report is a script, not a CLI command, until its checks have
  been seen on more data.
- **D-079** (limits D-077) Drift is not judged on recordings shorter than 60 s.
  The standard error assumes independent noise and real latency noise comes in
  bursts, so short recordings gave estimates that changed sign between episodes.
  Cost: with all five episodes shorter than 60 s the drift check has not been
  shown to work.
- **D-080** The joint line shows stalls, not "gaps that could hold N messages".
  Bursty joint timestamps made the second number meaningless (912 of 2058).
- **D-081** Capture gaps are listed with their position, so a loss at the start
  of a recording can be told from one in the middle.
- **D-082** (revised) The camera clock is treated as a continuous counter that is
  not reset at each recording. The difference between two episodes' offsets
  matches the gap between their start times, and three episodes imply the same
  counter start. I do not claim it is system uptime. The first version of this
  entry withdrew the idea because I read milliseconds as seconds.
- **D-083** Absolute camera offsets are compared between episodes only after
  correcting for the recordings' start times. Without that correction the
  numbers look meaningless.
- **D-084** Real-data results are reported as observations on five episodes. None
  of the placeholder limits (5 percent, 10 times, 100 ppm, 60 s) were tuned on
  them, and the findings are not generalised to other tasks.
