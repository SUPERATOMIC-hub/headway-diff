"""Build a pasteable prompt, or explicitly request an optional model review."""

import json
import os
from http.client import HTTPSConnection

MODEL = "gpt-6.3-astra"


def prompt(data, lang="en"):
    # Allow-list metrics. Exclude labels, exact service times, paths, IDs and CSV rows.
    stats = {
        side: {key: data[side][key] for key in ("count", "max_gap_s", "mean_wait_s")}
        for side in ("before", "after")
    }
    stats.update({
        "flags": data["flags"],
        "limit_s": data["limit_s"],
        "over_limit_count": len(data["long_gaps"]),
        "worsened_count": sum(g["worsened"] for g in data["long_gaps"]),
        "added_time_count": len(data["added"]),
        "removed_time_count": len(data["removed"]),
    })
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        f"Review this proposed transit schedule change in {language}. "
        "Use only the aggregate JSON below. In three short bullets, describe the "
        "largest rider-facing change, state a limitation, and suggest a specific "
        "manual check. Times ending in _s are seconds. Mean wait assumes uniform "
        "passenger arrivals within each schedule's own service span. A missing time "
        "may be a retiming. Never infer actual cancellations, causes or ridership. "
        "Do not invent a time of day or treat null as zero.\n\n"
        + json.dumps(stats, sort_keys=True, indent=2) + "\n"
    )


def explain(data, lang="en"):
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise ValueError("set OPENAI_API_KEY or use --format prompt for offline review")
    payload = json.dumps({"model": MODEL, "input": prompt(data, lang), "store": False})
    conn = HTTPSConnection("api.openai.com", timeout=60)
    try:
        conn.request("POST", "/v1/responses", body=payload, headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        })
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"OpenAI API returned HTTP {response.status}, try --format prompt")
        result = json.loads(response.read())
    finally:
        conn.close()
    if not isinstance(result, dict) or result.get("status") != "completed":
        raise ValueError("model review did not complete")
    chunks = [
        part["text"] for item in result.get("output", [])
        if isinstance(item, dict) and item.get("type") == "message"
        for part in item.get("content", [])
        if isinstance(part, dict) and part.get("type") == "output_text"
        and isinstance(part.get("text"), str)
    ]
    if not any(text.strip() for text in chunks):
        raise ValueError("model returned no review text")
    return "\n".join(chunks) + "\n"
