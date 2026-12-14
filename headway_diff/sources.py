"""Stream CSV and fixed-time GTFS inputs. No archive extraction or network I/O."""

import csv
import io
import re
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from zipfile import ZipFile

from .core import seconds

WEEK = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


class Tables:
    def __init__(self, root: Path, archive: ZipFile | None = None):
        self.root, self.archive = root, archive

    def has(self, name):
        if self.archive:
            return name in self.archive.namelist()
        return (self.root / name).is_file()

    def rows(self, name, columns):
        if not self.has(name):
            raise ValueError(f"{self.root}: missing {name}")
        if self.archive:
            if self.archive.namelist().count(name) != 1:
                raise ValueError(f"duplicate archive member {name}")
            stream = self.archive.open(name)
        else:
            stream = (self.root / name).open("rb")
        with stream, io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as text:
            reader = csv.DictReader(text, strict=True)
            fields = reader.fieldnames or []
            if len(set(fields)) != len(fields):
                raise ValueError(f"{name}: duplicate column names")
            missing = set(columns) - set(fields)
            if missing:
                raise ValueError(f"{name}: missing columns {', '.join(sorted(missing))}")
            for row in reader:
                if None in row or None in row.values():
                    raise ValueError(f"{name}:{reader.line_num}: wrong number of fields")
                yield row


@contextmanager
def _tables(path):
    if path.is_dir():
        yield Tables(path)
    else:
        with ZipFile(path) as archive:
            yield Tables(path, archive)


def _date(text):
    if not re.fullmatch("[0-9]{8}", text):
        raise ValueError(f"invalid GTFS date {text!r}")
    return datetime.strptime(text, "%Y%m%d").date()


def _active_services(tables: Tables, day: date) -> set[str]:
    services = set()
    if tables.has("calendar.txt"):
        seen = set()
        for row in tables.rows("calendar.txt", ["service_id", "start_date", "end_date", *WEEK]):
            service = row["service_id"]
            if not service or service in seen:
                raise ValueError("calendar.txt: empty or repeated service_id")
            seen.add(service)
            value = row[WEEK[day.weekday()]]
            start, end = _date(row["start_date"]), _date(row["end_date"])
            if start > end or value not in ("0", "1"):
                raise ValueError("calendar.txt: invalid date range or weekday flag")
            if start <= day <= end and value == "1":
                services.add(service)
    elif not tables.has("calendar_dates.txt"):
        raise ValueError("GTFS needs calendar.txt or calendar_dates.txt")
    if tables.has("calendar_dates.txt"):
        seen = set()
        target = day.strftime("%Y%m%d")
        for row in tables.rows("calendar_dates.txt", ["service_id", "date", "exception_type"]):
            if row["date"] != target:
                continue
            service = row["service_id"]
            if not service or service in seen:
                raise ValueError("calendar_dates.txt: empty or repeated service for selected day")
            seen.add(service)
            if row["exception_type"] == "1":
                services.add(service)
            elif row["exception_type"] == "2":
                services.discard(service)
            else:
                raise ValueError("calendar_dates.txt: expected exception_type 1 or 2")
    return services


def _departures(tables, day, route, stop, direction):
    active = _active_services(tables, day)
    trips = {}
    for row in tables.rows("trips.txt", ["route_id", "service_id", "trip_id"]):
        if row["route_id"] != route or row["service_id"] not in active:
            continue
        tid, d = row["trip_id"], row.get("direction_id", "")
        if not tid or tid in trips or d not in ("", "0", "1"):
            raise ValueError("trips.txt: invalid trip_id or direction_id")
        if direction is not None and d == "":
            raise ValueError("selected route lacks direction_id, omit --direction")
        if direction is None or d == direction:
            trips[tid] = d

    templates = set()
    if tables.has("frequencies.txt"):
        templates = {r["trip_id"] for r in tables.rows("frequencies.txt", ["trip_id"])}
    times, directions = [], set()
    for row in tables.rows("stop_times.txt", ["trip_id", "stop_id", "departure_time"]):
        tid = row["trip_id"]
        if tid not in trips or row["stop_id"] != stop:
            continue
        pickup = row.get("pickup_type", "")
        if pickup == "1":
            continue
        if pickup not in ("", "0"):
            raise ValueError("conditional pickup is unsupported at this stop")
        if tid in templates:
            raise ValueError("frequency-based trips are unsupported at this stop")
        directions.add(trips[tid])
        if len(directions) > 1:
            raise ValueError("multiple directions at the selected stop, supply --direction")
        times.append(seconds(row["departure_time"]))
    return times, next(iter(directions), None)


def load_pair(before: Path, after: Path, *, day=None, route=None, stop=None, direction=None):
    """Read two prefiltered CSVs or two GTFS feeds, never a mixture."""
    paths = [before, after]
    csv_inputs = [p.suffix.lower() == ".csv" and not p.is_dir() for p in paths]
    if all(csv_inputs):
        if any(x is not None for x in (day, route, stop, direction)):
            raise ValueError("CSV inputs must be prefiltered, remove GTFS options")
        return tuple(
            [seconds(r["departure_time"]) for r in Tables(p.parent).rows(p.name, ["departure_time"])]
            for p in paths
        )
    if any(csv_inputs):
        raise ValueError("use two CSVs or two GTFS feeds")
    if not day or not route or not stop:
        raise ValueError("GTFS needs --date YYYY-MM-DD, --route and --stop")
    results = []
    for path in paths:
        with _tables(path) as tables:
            results.append(_departures(tables, day, route, stop, direction))
    (a, d1), (b, d2) = results
    if d1 is not None and d2 is not None and d1 != d2:
        raise ValueError("direction differs between feeds, check the selected stop")
    return a, b
