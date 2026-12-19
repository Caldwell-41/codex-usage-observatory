"""Resample contiguous readings together, with a fixed seed for repeatable reports."""

from collections import defaultdict
from datetime import datetime, timezone
from itertools import groupby
from math import ceil
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DRAWS = 20_000
BLOCK = 6


def group(rows, key):
    result = defaultdict(list)
    for row in rows:
        result[key(row)].append(row)
    return result


def interval(values, draws):
    if len(values) < draws * 0.95:
        return None
    values.sort()

    def quantile(p):
        i = (len(values) - 1) * p
        return values[int(i)] * (1 - i % 1) + values[ceil(i)] * (i % 1)

    return quantile(0.025), quantile(0.975)


def sums(rows, weights=None):
    def total(field):
        return sum(getattr(b, field) for b in rows)

    u, c, o = (total(k) for k in ("uncached", "cached", "output"))
    points = total("points")
    w = weights.tokens(u, c, o) if weights else total("weighted")
    return dict(
        points=points,
        calls=total("calls"),
        uncached=u,
        cached=c,
        output=o,
        raw=u + c + o,
        weighted=w,
        rate=w / points if points else None,
        raw_rate=(u + c + o) / points if points else None,
    )


def blocks(rows, labels):
    # Precompute each possible circular block. The last block may be partial.
    tables = []
    for _, part in groupby(rows, key=lambda r: (r.plan, r.meter, r.window, r.segment)):
        part = list(part)
        n = len(part)
        doubled = part + part
        for size, count in ((BLOCK, n // BLOCK), (n % BLOCK, 1)):
            if not size or not count:
                continue
            table = []
            for i in range(n):
                values = [0.0] * (3 * len(labels))
                for b in doubled[i : i + size]:
                    for j, include in enumerate(labels):
                        if include(b):
                            values[3 * j] += b.points
                            values[3 * j + 1] += b.weighted
                            values[3 * j + 2] += b.raw
                table.append(values)
            tables.append((table, count))
    return tables


def bootstrap(rows, labels, rng, draws=DRAWS):
    tables = blocks(rows, labels)
    for _ in range(draws):
        values = [0.0] * (3 * len(labels))
        for table, count in tables:
            for _ in range(count):
                block = rng.choice(table)
                for j, v in enumerate(block):
                    values[j] += v
        yield values


def rate(rows, rng, draws=DRAWS):
    result = sums(rows)
    result.update(ci=None, raw_ci=None, samples=[])
    if not result["points"] or len(rows) <= BLOCK:
        return result
    raw = []
    for points, weighted, tokens in bootstrap(rows, [lambda b: True], rng, draws):
        result["samples"].append(weighted / points if points else None)
        if points:
            raw.append(tokens / points)
    result["ci"] = interval([x for x in result["samples"] if x is not None], draws)
    result["raw_ci"] = interval(raw, draws)
    if result["ci"] and result["ci"][0] == result["ci"][1]:
        result["ci"] = None
    if result["raw_ci"] and result["raw_ci"][0] == result["raw_ci"][1]:
        result["raw_ci"] = None
    return result


def compare(new, old):
    if not new["rate"] or not old["rate"]:
        return None, None
    ratio = new["rate"] / old["rate"]
    if not (new["ci"] and old["ci"]):
        return ratio, None
    pairs = [a / b for a, b in zip(new["samples"], old["samples"]) if a and b]
    return ratio, interval(pairs, len(new["samples"]))


def work_hours(rows, rng, draws=DRAWS):
    try:
        uk, east, west = [
            ZoneInfo(k) for k in ("Europe/London", "America/New_York", "America/Los_Angeles")
        ]
    except ZoneInfoNotFoundError:
        return {}, None

    def working(t, z):
        local = datetime.fromtimestamp(t, timezone.utc).astimezone(z)
        return local.weekday() < 5 and 9 <= local.hour < 17

    def region(t):
        return int(working(t, uk)) + 2 * int(working(t, east) or working(t, west))

    categories = {r.time: region(r.time) for r in rows}
    # Eastern and Pacific business hours overlap and cover the central zones.
    names = ["Neither", "UK only", "US only", "Both", "Either"]
    masks = [lambda b, i=i: categories[b.time] == i for i in range(4)]
    masks.append(lambda b: categories[b.time] != 0)
    results, changes, per_active = {}, [[] for _ in names], {}
    for name, mask in zip(names, masks):
        subset = [r for r in rows if mask(r)]
        result = sums(subset)
        per_active[name] = result["weighted"] / len(subset) if subset else None
        ref = results.get("Neither", {}).get("rate")
        result["change"] = 100 * (result["rate"] / ref - 1) if ref and result["rate"] else None
        result["ci"] = None
        results[name] = result
    if not per_active["Neither"] or not per_active["Either"] or len(rows) <= BLOCK:
        return results, None
    for sample in bootstrap(rows, masks, rng, draws):
        if sample[0] and sample[1]:
            for i in range(1, len(names)):
                p, wt = sample[3 * i : 3 * i + 2]
                if p:
                    changes[i].append(100 * ((wt / p) / (sample[1] / sample[0]) - 1))
    for name, values in zip(names[1:], changes[1:]):
        results[name]["ci"] = interval(values, draws)
    return results, 100 * (per_active["Either"] / per_active["Neither"] - 1)
