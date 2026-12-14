"""Command-line interface for headway-diff."""

import argparse
import csv
import json
import sys
from datetime import date
from http.client import HTTPException
from pathlib import Path
from zipfile import BadZipFile

from . import report, review
from .core import compare
from .sources import load_pair


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="headway-diff",
        description="Review two timetables at one boarding stop on one service day.",
    )
    parser.add_argument("before", type=Path, help="CSV, GTFS directory or GTFS zip")
    parser.add_argument("after", type=Path, help="same type of schedule as before")
    parser.add_argument("--date", type=date.fromisoformat, help="GTFS service day YYYY-MM-DD")
    parser.add_argument("--route", help="GTFS route_id")
    parser.add_argument("--stop", help="GTFS stop_id")
    parser.add_argument("--direction", choices=["0", "1"], help="GTFS direction_id")
    parser.add_argument("--max-gap", type=int, default=15, metavar="MINUTES",
                        help="flag gaps strictly above this many minutes (default 15)")
    parser.add_argument("--format", choices=["md", "json", "html", "svg", "prompt", "ai"],
                        default="md", help="only ai calls the OpenAI API and may incur charges")
    parser.add_argument("--lang", choices=["en", "zh"], default="en")
    parser.add_argument("--fail-on-regression", action="store_true",
                        help="return 1 if review flags were raised")
    parser.add_argument("-o", "--output", type=Path, help="write a new UTF-8 file instead of stdout")
    args = parser.parse_args(argv)
    try:
        if args.output is not None and args.output.exists():
            raise ValueError(f"output already exists: {args.output}, choose a new path")
        before, after = load_pair(
            args.before, args.after, day=args.date, route=args.route,
            stop=args.stop, direction=args.direction,
        )
        data = compare(before, after, args.max_gap * 60)
        if args.format == "json":
            output = json.dumps(data, indent=2, sort_keys=True) + "\n"
        else:
            render = {"md": report.markdown, "html": report.html, "svg": report.timeline,
                      "prompt": review.prompt, "ai": review.explain}[args.format]
            output = render(data, args.lang)
        if args.output is not None:
            with args.output.open("x", encoding="utf-8", newline="\n") as f:
                f.write(output)
        else:
            sys.stdout.write(output)
    except (OSError, HTTPException, csv.Error, ValueError, BadZipFile, RuntimeError) as exc:
        parser.error(str(exc))
    return 1 if args.fail_on_regression and data["flags"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
