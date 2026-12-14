"""Render reports from computed values only. Source strings never become markup."""

from collections import Counter
from html import escape

from .core import clock, seconds

FLAGS = {
    "service_removed": ("All departures removed", "新表无可乘班次"),
    "later_start": ("Later first departure", "首班推迟"),
    "earlier_end": ("Earlier last departure", "末班提前"),
    "fewer_departures": ("Fewer departures", "班次减少"),
    "longer_gap": ("Longer gap above limit", "超限间隔变长"),
    "new_coincidences": ("More simultaneous departures", "同一时刻发车增多"),
}


def _minutes(n):
    return "—" if n is None else f"{n / 60:.2f}".rstrip("0").rstrip(".")


def _labels(lang):
    def label(en, zh):
        return zh if lang == "zh" else en
    return label


def _metrics(data, lang):
    tr = _labels(lang)
    for key, title in [
        ("count", tr("Departures", "班次数")),
        ("first", tr("First departure", "首班")),
        ("last", tr("Last departure", "末班")),
        ("max_gap_s", tr("Longest gap (min)", "最长间隔（分钟）")),
        ("mean_wait_s", tr("Expected wait (min)", "预计候车（分钟）")),
    ]:
        values = (data[side][key] for side in ("before", "after"))
        yield [title, *[_minutes(v) if key.endswith("_s") else str(v if v is not None else "—")
                        for v in values]]


def _flags(data, lang):
    tr = _labels(lang)
    return [tr(*FLAGS[f]) for f in data["flags"]] or [tr("No review flags", "未触发复核规则")]


def _gap_rows(data, lang):
    tr = _labels(lang)
    yield [tr("Interval", "时段"), tr("Minutes", "间隔（分钟）"),
           tr("Prior max (min)", "旧表最长（分钟）"), tr("Worsened", "是否变长")]
    for g in data["long_gaps"]:
        yield [g["start"] + " – " + g["end"], _minutes(g["duration_s"]),
               _minutes(g["prior_max_s"]), tr("Yes", "是") if g["worsened"] else tr("No", "否")]


def _changes(data, lang):
    tr = _labels(lang)
    return [(tr("Removed times", "移除时刻"), data["removed"]),
            (tr("Added times", "新增时刻"), data["added"]),
            (tr("New or increased coincidences", "新增或增多的同时发车"), data["new_coincidences"])]


def _note(lang):
    return _labels(lang)(
        "Times are scheduled. A removed time can be a retimed trip. Expected wait assumes "
        "uniform arrivals between each timetable’s first and last departure. Check service "
        "dates, direction and stop IDs before treating a change as a cancellation.",
        "按计划发车时刻对比。原时刻消失可能是调时。预计候车时间按各表首末班之间乘客均匀到站估算。"
        "判断是否取消班次前，请复核运营日、方向和站点编号。")


def markdown(data, lang="en"):
    tr = _labels(lang)
    lines = ["# Headway Diff", "", " · ".join(_flags(data, lang)), "",
             "| " + " | ".join([tr("Metric", "指标"), tr("Before", "旧表"), tr("After", "新表")]) + " |",
             "| --- | ---: | ---: |"]
    lines.extend("| " + " | ".join(row) + " |" for row in _metrics(data, lang))
    for label, times in _changes(data, lang):
        lines += ["", f"**{label}**  " + (", ".join(times) or "—")]
    lines += ["", "## " + tr("Gaps above", "超限间隔 >") + f' {_minutes(data["limit_s"])} min', ""]
    rows = _gap_rows(data, lang)
    lines += ["| " + " | ".join(next(rows)) + " |", "| --- | ---: | ---: | --- |"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    if not data["long_gaps"]:
        lines.append("| — | — | — | — |")
    return "\n".join([*lines, "", _note(lang), ""])


def timeline(data, lang="en"):
    """A self-contained SVG with a common service-day axis and exact-time tooltips."""
    tr = _labels(lang)
    old, new = (list(map(seconds, data[s]["departures"])) for s in ("before", "after"))
    left, right = min(old + new), max(old + new)
    step = next((k * 60 for k in (1, 2, 5, 10, 15, 20, 30, 60, 120, 180, 240, 360, 720)
                 if (right - left) <= k * 60 * 7), 86400)
    lo = left // step * step
    hi = max(lo + step, ((right + step - 1) // step) * step)
    def x(t):
        return round(154 + (t - lo) / (hi - lo) * 748, 2)

    title = tr("Scheduled departures", "计划发车时刻")
    amber, ink, teal = "#bc451a", "#142f41", "#007362"
    gap_title = tr("Gap", "间隔") + f' &gt; {_minutes(data["limit_s"])} min'
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="292" viewBox="0 0 960 292" '
        f'role="img" aria-label="{title}" font-family="Arial, sans-serif" fill="{ink}">',
        f'<title>{title}</title>',
        '<rect width="960" height="292" fill="#f3f6f7" rx="16"/>',
        f'<text x="30" y="42" font-size="21" font-weight="700">{title}</text>',
        f'<rect x="737" y="27" width="17" height="13" fill="#ffd8b8" stroke="{amber}" rx="3"/>',
        f'<text x="765" y="40" font-size="16" fill="{amber}">{gap_title}</text>',
    ]
    for t in range(lo, hi + 1, step):
        parts += [
            f'<path d="M{x(t)},72 V235" stroke="#ccd7dc" stroke-dasharray="4 4"/>',
            f'<text x="{x(t)}" y="264" text-anchor="middle" font-size="15">{clock(t)[:5]}</text>',
        ]
    for gap in data["long_gaps"]:
        a, b = x(seconds(gap["start"])), x(seconds(gap["end"]))
        minutes = _minutes(gap["duration_s"])
        parts.append(f'<rect x="{a}" y="169" width="{b-a:.2f}" height="56" '
                     f'fill="#ffd8b8" rx="5"><title>{minutes} min</title></rect>')
        if b - a > 92:
            parts.append(f'<text x="{(a+b)/2}" y="161" text-anchor="middle" '
                         f'fill="{amber}" font-size="16" font-weight="700">{minutes} min</text>')
    for times, label, y, color in [
        (old, tr("Before", "旧表"), 102, ink), (new, tr("After", "新表"), 197, teal)
    ]:
        parts += [
            f'<text x="30" y="{y-3}" font-size="19" font-weight="700" fill="{color}">{label}</text>',
            f'<text x="30" y="{y+19}" font-size="15">{len(times)} {tr("trips", "班")}</text>',
            f'<path d="M154,{y} H902" stroke="{color}" stroke-opacity=".24" stroke-width="2"/>',
        ]
        for t, count in Counter(times).items():
            width = 5 if count == 1 else 9
            parts.append(f'<path d="M{x(t)},{y-14} v28" stroke="{color}" stroke-width="{width}" '
                         f'stroke-linecap="round"><title>{clock(t)} × {count}</title></path>')
    return "\n".join([*parts, "</svg>", ""])


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#e6edee;color:#142f41;font:16px/1.6 system-ui,sans-serif}
main{max-width:1040px;margin:32px auto;background:white;padding:4%;border-radius:20px}
header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px}
b{color:#007362;letter-spacing:.12em} h1{font-size:clamp(24px,4vw,40px);margin:20px 0 8px}
h2{font-size:20px;margin:26px 0 12px}
.flag{display:inline-block;border:1px solid #b7cccf;padding:3px 12px;border-radius:24px;margin:0 6px 8px 0}
figure{overflow-x:auto;margin:20px 0}svg{display:block;width:100%;height:auto;min-width:620px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:right;border-bottom:1px solid #d3dedf;padding:10px 6px}
th{font-weight:600;background:#f3f6f7}th:first-child,td:first-child{text-align:left}
td:last-child{color:#007362;font-weight:600}
details{border-bottom:1px solid #d3dedf;padding:12px 0}summary{cursor:pointer;font-weight:600}
code{display:inline-block;background:#edf5f4;margin:4px 4px 0 0;padding:3px 9px;border-radius:5px}
footer{font-size:14px;color:#526471;margin-top:24px}
@media(max-width:600px){body{background:white;font-size:14px}main{margin:0}th,td{padding:8px 3px}}
@media print{body{background:white}main{padding:0;margin:0}svg{min-width:0}figure,table{break-inside:avoid}}
"""


def html(data, lang="en"):
    tr = _labels(lang)
    def table(headers, rows):
        head = "".join(f'<th scope="col">{escape(c)}</th>' for c in headers)
        body = "".join("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in row) + "</tr>"
                       for row in rows)
        return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"

    flags = "".join(f'<span class="flag">{flag}</span>' for flag in _flags(data, lang))
    summary = table([tr("Metric", "指标"), tr("Before", "旧表"), tr("After", "新表")],
                    _metrics(data, lang))
    rows = _gap_rows(data, lang)
    gaps = table(next(rows), rows) if data["long_gaps"] else tr("None", "无")
    times = ""
    for title, values in [*_changes(data, lang), (tr("All before", "旧表全部时刻"), data["before"]["departures"]),
                          (tr("All after", "新表全部时刻"), data["after"]["departures"])]:
        items = "".join(f"<code>{escape(v)}</code>" for v in values)
        times += f"<details><summary>{title} ({len(values)})</summary>{items}</details>"
    return f"""<!DOCTYPE html>
<html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Headway Diff · {tr("Timetable review", "时刻表对比")}</title><style>{CSS}</style>
<main><header><b>HEADWAY DIFF</b><span>{tr("Gap limit", "间隔上限")} · {_minutes(data['limit_s'])} min</span></header>
<h1>{tr("Timetable review", "公交时刻表对比")}</h1>{flags}
<figure>{timeline(data, lang)}</figure>
{summary}
<h2>{tr("Gaps above the limit", "超限间隔")}</h2>{gaps}
<h2>{tr("Departure details", "发车时刻明细")}</h2>{times}
<footer>{_note(lang)}</footer></main></html>
"""
