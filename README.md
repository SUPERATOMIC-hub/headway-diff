# Headway Diff

[简体中文](README.zh-CN.md) · [Example report](docs/review.md) · [Contributing](CONTRIBUTING.md)

Compare two transit timetables at a single boarding stop. Find the gaps a rider
would notice, see which departure times changed, and flag changes for review
in a pull request. Python 3.10+ with no runtime dependencies.

![Two rows of departures. The proposed timetable has a 30 minute gap between 08:10 and 08:40.](docs/timeline.svg)

The synthetic example loses the 08:20 and 08:30 times and adds an 08:45
departure. The last bus moves from 09:00 to 08:50. The longest gap triples
even though the net change is only two departures.

## Try the example

Run these commands from the repository root. On Windows, `py -3` can replace `python`.

```sh
python -m headway_diff examples/before.csv examples/after.csv
python -m headway_diff examples/before.csv examples/after.csv --format html -o review.html
```

Open `review.html` locally. Expand the time lists to audit individual changes.
Choose a new output path for each run. To install the optional command-line
entry point, run `python -m pip install .` and use `headway-diff` in place of
`python -m headway_diff`.

## Bring your own schedule

**CSV.** Supply two UTF-8 files ending in `.csv`. Filter each to the same day,
route, boarding stop and direction **before** exporting. Only the
`departure_time` column is read. Extra columns are ignored. Each row counts,
including repeated times. A header without rows represents no service.

```csv
departure_time
23:55:00
24:05:00
24:15:00
```

**GTFS Schedule.** Pass ZIP archives with tables at the root, or unpacked
directories. Replace the date and IDs below with values valid in both feeds.

```sh
python -m headway_diff old.zip new.zip --date 2026-01-05 --route 17 --stop A --direction 0 --max-gap 20 --format json
```

- The service day comes from `calendar.txt` and exceptions in `calendar_dates.txt`.
  A dates-only feed works. Use service-day times such as `25:10:00` after midnight.
- Match `route_id` and `stop_id` exactly. A route number printed on a vehicle
  may differ from its ID. Set `--direction` when both directions board at a stop.
  If a feed omits direction IDs, verify that the stop serves only one direction.
- The reader keeps repeated visits and skips no-pickup events. It rejects selected
  frequency templates, conditional pickup and missing departure times.
  Timed estimates are used as supplied. Use trusted, fixed-schedule feeds.
- Check ID stability and calendar coverage first. A missing ID or a date outside
  one feed's coverage can look like lost service. Branches sharing the same IDs
  are pooled. No real-time information, trip matching or interpolation is used.
  See the [GTFS reference](https://gtfs.org/documentation/schedule/reference/).

## Reading the comparison

| Signal | Interpretation |
| --- | --- |
| Removed / added | Exact differences between departure times, preserving multiplicity. A retimed trip appears on both lists. |
| Long gap | Consecutive new times more than `--max-gap` minutes apart (default 15). All are shown. |
| Worsened gap | A long gap contains an old time strictly inside it and exceeds the longest overlapping positive old interval. This conservative rule can miss shifts near an existing long gap. |
| Expected wait | For positive service span and gaps *h* in seconds, Σ*h*² / (2Σ*h*). Uniform arrivals are assumed separately over each version's first-to-last span. Undefined values appear as a dash or JSON null. |

The review flags cover lost service, a later start, an earlier end, lower
departure count, worsened gaps and an increase in simultaneous departures.
A flag calls for human review. The data alone cannot establish why a time changed.

## Automation

```sh
python -m headway_diff examples/before.csv examples/after.csv --fail-on-regression --format md
```

This example intentionally exits **1**. Without `--fail-on-regression`, a valid
comparison exits **0**. Invalid inputs, two empty schedules and operational
errors exit **2**. JSON schema version 1 expresses durations ending in `_s`
in seconds. Use `--lang zh` for Chinese reports or `--format svg` for the chart.

## Optional review with ChatGPT or Codex

```sh
python -m headway_diff examples/before.csv examples/after.csv --format prompt
```

This works offline. Inspect the prompt, then paste it into a model of your choice.
Only counts, durations and flag names are included. Compare any interpretation
with the deterministic report before changing a schedule.

Only `--format ai` makes a network request. It sends the same prompt to the
[OpenAI Responses API](https://developers.openai.com/api/docs/quickstart)
with `gpt-6.3-astra` and `store: false`. It requires an independently configured
`OPENAI_API_KEY`, model access and API billing. Charges may apply. Do not commit
a key or use private inputs without permission. Model output never decides the
exit status of a successful comparison.

## Development

```sh
python -m unittest discover -s tests -v
```

The suite runs offline, mocks the optional API, checks the examples against
generated reports and compares interval matching with a brute-force reference.
Contributions are welcome under the [MIT license](LICENSE).
