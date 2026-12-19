"""Public weekly aggregates. Closed field sets, without IDs or precise times."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from statistics import median

from .collect import METERS, PLANS
from .models import ALL, MODELS, SHORT_LIMIT, SPEEDS, STANDARD, V1_MODEL, V2_MODELS
from .pricing import api_per_point
from .stats import group

MAX_BYTES = 1024 * 1024
MAX_SPANS = 2200
TOO_LARGE = (
    "The public limit is 1 MiB and 2,200 spans per week. "
    "Run prepare for one model with --model MODEL_ID and matching device exports. "
    "If it still exceeds the limit, keep the week private."
)
DAYS = timedelta(days=7)
PATH = re.compile(
    r"submissions/(\d{4}-\d{2}-\d{2})/([a-f0-9]{24})(?:\.([a-z0-9.-]+))?\.json", re.ASCII
)
SPAN = {"day", "plan", "meter", "window", "start", "end"}
COUNTS = {"calls", "uncached", "cached", "output"}
ACTIVITY = COUNTS | {"writes", "model", "speed", "context"}
LICENSE = "CC0-1.0"
NOTICE = (
    "Public sharing links this activity to your GitHub account. The week, active days, "
    "models, speed, context size bands, plan, meter readings, reset order, mixed periods, "
    "calls and token totals will be public. Your handle, numeric ID in the commit email "
    "and stable filename link your weeks and models. A public fork or branch exposes the "
    "file even before a PR opens. Copies can persist after deletion. Publishing dedicates "
    "these aggregates under CC0 1.0 for anyone to reuse. Review the exact JSON below."
)


def monday(day):
    return day - timedelta(days=day.weekday())


def latest_week():
    return monday(datetime.now(timezone.utc).date()) - DAYS


def participant(number):
    if not str(number).isascii() or not str(number).isdigit() or int(number) <= 0:
        raise ValueError("Expected a numeric GitHub account ID")
    return sha256(f"codex-observatory-v1/{int(number)}".encode()).hexdigest()[:24]


def public_path(week, number, model=V1_MODEL, schema=3):
    # One path for every new submission mode, even if two PRs race.
    suffix = "." + model if schema == 2 else ""
    return f"submissions/{week}/{participant(number)}{suffix}.json"


def path_for(doc, number):
    return public_path(doc["week"], number, doc.get("model"), doc["schema"])


def encode(doc):
    return (json.dumps(doc, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def status(row):
    if not row.reason:
        return "isolated"
    if row.reason == "mixed models":
        return "mixed"
    if row.reason in {"mixed or missing meter", "nonstandard speed or cache writes"}:
        return "excluded"
    return None  # Unknown opening, unsupported activity/plan or unpaired increase.


def packet(rows, week):
    """Merge adjacent observations, keeping shared meter movements in a single span."""
    first, last = str(week), str(week + DAYS)
    spans = []
    windows = defaultdict(dict)
    prev = None
    for b in rows:
        if not first <= b.day < last:
            continue
        label = status(b)
        if not label:
            prev = None
            continue
        if not b.calls:
            continue
        # Preserve changes in model mix or recorded tier. Input size alone never splits the meter.
        composition = frozenset(
            (m, speed, bool(counts["writes"])) for (m, speed, _), counts in b.activity.items()
        )
        key = (b.plan, b.meter, b.window, b.day, label, composition)
        if prev != key or spans[-1]["end"] != b.start:
            ids = windows[b.plan, b.meter]
            spans.append(
                dict(
                    day=(date.fromisoformat(b.day) - week).days,
                    plan=b.plan,
                    meter=b.meter,
                    window=ids.setdefault(b.window, len(ids) + 1),
                    start=b.start,
                    status=label,
                    activity=defaultdict(Counter),
                )
            )
        item = spans[-1]
        item["end"] = b.end
        for tag, counts in b.activity.items():
            item["activity"][tag].update(counts)
        prev = key

    for item in spans:
        item["activity"] = [
            dict(model=m, speed=s, context=c, **counts)
            for (m, s, c), counts in sorted(item["activity"].items())
        ]
    require(spans, "No selected measurements with usable meters for this week")
    return {"schema": 3, "license": LICENSE, "week": first, "spans": spans}


def bounded(row, fields):
    require(
        all(type(row[k]) is int and 0 <= row[k] <= 10**12 for k in fields),
        "Counts must be bounded non-negative integers",
    )


def check_counts(a):
    bounded(a, COUNTS)
    n = a["calls"]
    total = a["uncached"] + a["cached"] + a["output"]
    require(1 <= n <= 1_000_000 and n <= total <= n * 10_000_000, "Implausible token or call count")


def check_activity(row):
    activities = row["activity"]
    require(
        type(activities) is list and 1 <= len(activities) <= len(MODELS) * len(SPEEDS) * 3,
        "Expected model activity",
    )
    previous = None
    models = set()
    for a in activities:
        require(type(a) is dict and set(a) == ACTIVITY, "Unexpected activity fields")
        check_counts(a)
        bounded(a, {"writes"})
        key = a["model"], a["speed"], a["context"]
        require(
            all(type(x) is str for x in key)
            and a["model"] in MODELS
            and a["speed"] in SPEEDS
            and a["context"] in {"short", "long", "unknown"},
            "Unsupported model, speed or context",
        )
        require(previous is None or previous < key, "Duplicate or unordered activity")
        previous = key
        models.add(a["model"])
        inputs = a["uncached"] + a["cached"]
        if a["context"] == "short":
            require(inputs <= a["calls"] * SHORT_LIMIT, "Inconsistent short input count")
        elif a["context"] == "long":
            require(inputs >= a["calls"] * (SHORT_LIMIT + 1), "Inconsistent long input count")
        else:
            require(a["calls"] > 1, "Single calls must have a known size band")
        if row["status"] == "isolated":
            require(
                a["speed"] in STANDARD and not a["writes"],
                "Nonstandard speed or writes cannot contribute to rates",
            )
    require(
        row["status"] in ("isolated", "mixed", "excluded")
        and (row["status"] == "mixed") == (len(models) > 1),
        "Invalid attribution",
    )


def validate(raw):
    require(len(raw) <= MAX_BYTES, TOO_LARGE)
    try:
        doc = json.loads(raw)
        require(encode(doc) == raw, "Use the exact generated JSON")
    except (ValueError, RecursionError, OverflowError):
        raise ValueError("Invalid or noncanonical JSON. Regenerate with prepare.") from None
    require(
        type(doc) is dict and type(doc.get("schema")) is int and doc["schema"] in (1, 2, 3),
        "Unsupported submission format",
    )
    legacy = doc["schema"] < 3
    fields = {"model", "speed"} if legacy else {"license"}
    require(set(doc) == {"schema", "week", "spans"} | fields, "Unexpected top-level fields")
    if legacy:
        require(
            type(doc["model"]) is str
            and doc["model"] in V2_MODELS
            and (doc["schema"] != 1 or doc["model"] == V1_MODEL)
            and doc["speed"] == "standard",
            "Unsupported legacy model or speed",
        )
    else:
        require(doc["license"] == LICENSE, "Expected CC0-1.0 data terms")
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
    require(type(rows) is list and rows, "No usable data")
    require(len(rows) <= MAX_SPANS, TOO_LARGE)
    previous = {}
    window_start_day = {}
    last_key = None
    moved = 0
    for r in rows:
        require(
            type(r) is dict and set(r) == SPAN | (COUNTS if legacy else {"status", "activity"}),
            "Unexpected span fields",
        )
        require(
            type(r["plan"]) is str
            and r["plan"] in PLANS
            and type(r["meter"]) is str
            and r["meter"] in METERS.values(),
            "Unsupported plan or meter",
        )
        bounded(r, SPAN - {"meter", "plan"})
        if legacy:
            check_counts(r)
        else:
            check_activity(r)
        key = r["plan"], r["meter"]
        require(last_key is None or key >= last_key, "Unsorted series")
        last_key = key
        require(r["day"] < 7 and r["start"] <= r["end"] <= 100, "Invalid day or percentage")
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


def activities(doc, row):
    if doc["schema"] == 3:
        return row["activity"]
    return [
        dict(
            model=doc["model"],
            speed="unrecorded",
            context="unknown",
            writes=0,
            **{k: row[k] for k in COUNTS},
        )
    ]


def digest(doc):
    # Detect relabelled copies even if tier, size bands or model names have changed.
    flattened = []
    for row in doc["spans"]:
        data = activities(doc, row)
        flattened.append(
            {
                **{k: row[k] for k in SPAN},
                **{k: sum(a[k] for a in data) for k in COUNTS | {"writes"}},
            }
        )
    return sha256(encode(flattened)).hexdigest()


def read_file(path):
    require(not path.is_symlink() and path.is_file(), "Expected a regular JSON file")
    with path.open("rb") as stream:
        return validate(stream.read(MAX_BYTES + 1))


def key_for(doc, who):
    return doc["week"], who, doc.get("model", ALL)


def conflicts(existing, key):
    week, who, model = key
    return any(
        w == week and person == who and (model == ALL or m in (ALL, model))
        for w, person, m in existing
    )


def history(root):
    seen = set()
    docs = {}
    for path in sorted((root / "submissions").glob("*/*.json")):
        match = PATH.fullmatch(path.relative_to(root).as_posix())
        require(match and not path.parent.is_symlink(), "Invalid submission path")
        week, who, suffix = match.groups()
        doc = read_file(path)
        require(doc["week"] == week, "Date mismatch in file name")
        require(
            suffix == (doc["model"] if doc["schema"] == 2 else None), "Model mismatch in file name"
        )
        key = key_for(doc, who)
        require(not conflicts(docs, key), "Duplicate participant and week")
        marker = digest(doc)
        require(marker not in seen, "Duplicate measurement set")
        seen.add(marker)
        docs[key] = doc
    return docs


def check_addition(path, raw, author_id, existing):
    doc = validate(raw)
    require(doc["schema"] == 3, "New submissions require v3. Update and prepare again.")
    require(path == path_for(doc, author_id), "Path must match the author and week")
    require(
        not conflicts(existing, key_for(doc, participant(author_id))),
        "Already submitted for this week. Include all chosen models in one contribution.",
    )
    marker = digest(doc)
    require(all(marker != digest(v) for v in existing.values()), "These measurements already exist")
    return doc


def series(doc):
    isolated = [r for r in doc["spans"] if r.get("status", "isolated") == "isolated"]
    grouped = group(isolated, lambda r: (activities(doc, r)[0]["model"], r["plan"], r["meter"]))
    for key, spans in grouped.items():
        points = sum(r["end"] - r["start"] for r in spans)
        days = len({r["day"] for r in spans if r["end"] > r["start"]})
        tokens = [a for r in spans for a in activities(doc, r)]
        u, c, o = (sum(a[k] for a in tokens) for k in ("uncached", "cached", "output"))
        weighted = MODELS[key[0]].tokens(u, c, o)
        api, flat_api = api_per_point(key[0], tokens, points)
        yield (
            key,
            dict(
                points=points,
                days=days,
                calls=sum(a["calls"] for a in tokens),
                rate=weighted / points if points else None,
                raw=(u + c + o) / points if points else None,
                api=api,
                flat_api=flat_api,
                share=c / (u + c + o),
                eligible=points >= 20 and days >= 2,
            ),
        )


def review(doc, existing):
    lines = [f"Week of {doc['week']} GMT. {len(doc['spans'])} spans."]
    by_meter = group(doc["spans"], lambda r: (r["plan"], r["meter"]))
    for (plan, meter), rows in by_meter.items():
        data = [a for r in rows for a in activities(doc, r)]
        models = ", ".join(sorted({a["model"] for a in data}))
        lines.append(f"{plan} {meter} · {models}")
        unknown = sum(a["calls"] for a in data if a["speed"] == "unrecorded")
        if unknown:
            lines.append(
                f"Speed unrecorded on {unknown} calls. Confirm standard speed before sharing."
            )
        jumps = [
            r
            for r in rows
            if r.get("status", "isolated") == "isolated"
            and r["end"] - r["start"] >= 10 * sum(a["calls"] for a in activities(doc, r))
        ]
        if jumps:
            lines.append(
                f"Review activity with at least 10 points per call in {len(jumps)} recorded period{'s' if len(jumps) != 1 else ''}. "
                "Check for missing work or delayed readings."
            )
        for status_name in ("mixed", "excluded"):
            spans = [r for r in rows if r.get("status") == status_name]
            if spans:
                points = sum(r["end"] - r["start"] for r in spans)
                lines.append(f"{points} {status_name} points omitted from all model rates.")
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
            f"{key[0]} {key[1]} {key[2]} / {s['calls']} calls / {s['points']} points / "
            f"{s['days']} active days / {s['share']:.1%} cached / {value} / {verdict}"
        )
        if s["rate"] and len(old) >= 5 and not 0.5 <= s["rate"] / median(old) <= 2:
            lines.append("Review unusually different rate. Check coverage, speed and mixed models.")
    return "\n".join(lines)
