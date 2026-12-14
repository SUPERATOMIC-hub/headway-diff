# Contributing

A useful issue includes the Python version, command, gap threshold and two
minimal schedules showing the problem. Replace station names and operator data
with invented values. Leave out API keys, personal information and restricted feeds.

For a rule change, give one example that should raise a flag and one that should
stay quiet. Keep calculations deterministic and independent of model output.
Include tests for boundary cases and update the English and Chinese guides.

Run the suite from the project root with Python 3.10 or later.

```sh
python -m unittest discover -s tests -v
```

If the example output changes intentionally, regenerate both tracked previews
and inspect the diff before committing.

```sh
python -m headway_diff examples/before.csv examples/after.csv --format md > docs/review.md
python -m headway_diff examples/before.csv examples/after.csv --format svg > docs/timeline.svg
git diff -- docs
```

Please submit one focused change per pull request. Explain the rider impact
and any assumptions about calendar or boarding rules. The test suite uses
fake API responses and needs no secrets.
