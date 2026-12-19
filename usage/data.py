"""Public data contract. No free text, precise timestamps or session identifiers."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256

from .collect import ASTRA, METERS, PLANS
from .stats import group, sums

MAX_BYTES = 128 * 1024
DAYS = timedelta(days=7)
PATH = re.compile(r"submissions/(\d{4}-\d{2}-\d{2})/([a-f0-9]{24})\.json", re.ASCII)
FIELDS = {"day", "plan", "meter", "window", "start", "end", "calls", "uncached", "cached", "output"}
SCHEMA = {"schema": 1, "model": ASTRA, "speed": "standard"}


def monday(day):
    return day - timedelta(days=day.weekday())


def latest_week():
    return monday(datetime.now(timezone.utc).date()) - DAYS


def participant(number):
    # A stable public namespace, not an anonymity guarantee.
    if not str(number).isascii() or not str(number).isdigit() or int(number) <= 0:
        raise ValueError("Expected a numeric GitHub account ID")
    return sha256(f"codex-observatory-v1/{int(number)}".encode()).hexdigest()[:24]


def public_path(week, number):
    return f"submissions/{week}/{participant(number)}.json"


def encode(doc):
    return (json.dumps(doc, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def packet(rows, week):
    """Aggregate by day and counter span. Stop each span at a reset or exclusion."""
    retained = [
        b for b in rows if not b.reason and week.isoformat() <= b.day < (week + DAYS).isoformat()
    ]
    data = []
    groups = group(retained, lambda b: (b.plan, b.meter))
    for (plan, meter), series in sorted(groups.items()):
        windows = {}
        chunks = group(series, lambda b: (b.day, b.window, b.segment))
        for (day, expiry, _), chunk in chunks.items():
            total = sums(chunk)
            if not total["calls"]:
                continue
            data.append(
                dict(
                    day=(date.fromisoformat(day) - week).days,
                    plan=plan,
                    meter=meter,
                    window=windows.setdefault(expiry, len(windows) + 1),
                    start=chunk[0].start,
                    end=chunk[-1].end,
                    **{k: total[k] for k in ("calls", "uncached", "cached", "output")},
                )
            )
    return {**SCHEMA, "week": week.isoformat(), "spans": data}


def validate(raw):
    require(len(raw) <= MAX_BYTES, "Submission exceeds 128 KiB")
    try:
        doc = json.loads(raw)
        require(encode(doc) == raw, "Use the exact generated JSON, without extra fields or edits")
    except (ValueError, RecursionError, OverflowError):
        raise ValueError("Invalid or noncanonical JSON. Regenerate with prepare.") from None
    require(
        type(doc) is dict and set(doc) == set(SCHEMA) | {"week", "spans"},
        "Unexpected top-level fields",
    )
    require(
        all(type(doc[k]) is type(v) and doc[k] == v for k, v in SCHEMA.items()),
        "Unsupported format, model or speed",
    )
    require(
        type(doc["week"]) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", doc["week"]),
        "Invalid week",
    )
    week = date.fromisoformat(doc["week"])
    require(
        week.isoformat() == doc["week"]
        and week.weekday() == 0
        and date(2025, 1, 1) <= week <= latest_week(),
        "Choose a completed Monday–Sunday GMT week",
    )
    rows = doc["spans"]
    require(type(rows) is list and 1 <= len(rows) <= 512, "No usable data or too many spans")
    previous = {}
    window_start_day = {}
    last_key = None
    moved = 0
    for r in rows:
        require(type(r) is dict and set(r) == FIELDS, "Unexpected span fields")
        require(
            type(r["plan"]) is str
            and r["plan"] in PLANS
            and type(r["meter"]) is str
            and r["meter"] in METERS.values(),
            "Unsupported plan or meter",
        )
        require(
            all(type(r[k]) is int and 0 <= r[k] <= 10**12 for k in FIELDS - {"meter", "plan"}),
            "Counts must be bounded non-negative integers",
        )
        key = r["plan"], r["meter"]
        require(last_key is None or key >= last_key, "Unsorted series")
        last_key = key
        require(r["day"] < 7 and r["start"] <= r["end"] <= 100, "Invalid day or percentage")
        require(
            1 <= r["calls"] <= 1_000_000
            and r["calls"] <= r["uncached"] + r["cached"] + r["output"] <= r["calls"] * 10_000_000,
            "Implausible token or call count",
        )
        prior = previous.get(key)
        if prior:
            require(
                r["day"] >= prior["day"] and 0 <= r["window"] - prior["window"] <= 1,
                "Unordered date or reset",
            )
            if r["window"] == prior["window"]:
                require(r["start"] >= prior["end"], "Overlapping or decreasing readings")

        else:
            require(r["window"] == 1, "First window must be 1")
        first_day = window_start_day.setdefault((key, r["window"]), r["day"])
        require(
            r["meter"] != "five_hour" or r["day"] <= first_day + 1,
            "Five-hour window spans too many dates",
        )
        moved += r["end"] - r["start"]
        previous[key] = r
    require(moved > 0, "No meter movement to measure")
    return doc


def digest(doc):
    return sha256(encode(doc["spans"])).hexdigest()


def read_file(path):
    require(not path.is_symlink() and path.is_file(), "Expected a regular JSON file")
    with path.open("rb") as stream:
        return validate(stream.read(MAX_BYTES + 1))


def history(root):
    seen = set()
    docs = {}
    for path in sorted((root / "submissions").glob("*/*.json")):
        match = PATH.fullmatch(path.relative_to(root).as_posix())
        require(match and not path.parent.is_symlink(), "Invalid submission path")
        week, who = match.groups()
        doc = read_file(path)
        require(doc["week"] == week, "Date mismatch in file name")
        marker = digest(doc)
        require(marker not in seen, "Duplicate measurement set")
        seen.add(marker)
        docs[week, who] = doc
    return docs


def check_addition(path, raw, author_id, existing):
    doc = validate(raw)
    require(path == public_path(doc["week"], author_id), "Path must match the author and week")
    require(
        (doc["week"], participant(author_id)) not in existing, "Already submitted for this week"
    )
    require(
        all(digest(doc) != digest(v) for v in existing.values()), "These measurements already exist"
    )
    return doc


def series(doc):
    grouped = group(doc["spans"], lambda r: (r["plan"], r["meter"]))
    for key, spans in grouped.items():
        points = sum(r["end"] - r["start"] for r in spans)
        days = len({r["day"] for r in spans if r["end"] > r["start"]})
        u, c, o = (sum(r[k] for r in spans) for k in ("uncached", "cached", "output"))
        weighted = (20 * u + c + 100 * o) / 20
        yield (
            key,
            dict(
                points=points,
                days=days,
                calls=sum(r["calls"] for r in spans),
                rate=weighted / points if points else None,
                raw=(u + c + o) / points if points else None,
                share=c / (u + c + o),
                eligible=points >= 20 and days >= 2,
            ),
        )


def review(doc, existing):
    from statistics import median

    lines = [f"Week of {doc['week']} GMT. {len(doc['spans'])} daily spans."]
    for key, s in series(doc):
        old = [
            item["rate"]
            for prev in existing.values()
            for k, item in series(prev)
            if k == key and item["eligible"]
        ]
        value = f"{s['rate']:,.0f} weighted tokens per point" if s["rate"] else "no movement"
        verdict = "eligible" if s["eligible"] else "too little activity for trends"
        lines.append(
            f"{key[0]} {key[1]} / {s['calls']} calls / {s['points']} points / "
            f"{s['days']} active days / {s['share']:.1%} cached / {value} / {verdict}"
        )
        if s["rate"] and len(old) >= 5 and not 0.5 <= s["rate"] / median(old) <= 2:
            lines.append("Review unusually different rate. Check coverage, speed and mixed models.")
    return "\n".join(lines)
