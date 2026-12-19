"""Pair new calls with account-wide counter increments before filtering."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from statistics import median

from .collect import METERS, stamp
from .models import MODELS, V1_MODEL, model_of

STEP = 600


@dataclass
class Bucket:
    plan: str
    meter: str
    window: int
    time: int
    start: int = 0
    end: int = 0
    calls: int = 0
    uncached: int = 0
    cached: int = 0
    output: int = 0
    segment: int = 0
    reason: str = ""
    model: str = V1_MODEL

    @property
    def day(self):
        return stamp(self.time)[:10]

    @property
    def points(self):
        return self.end - self.start

    @property
    def weighted(self):
        return MODELS[self.model].tokens(self.uncached, self.cached, self.output)

    @property
    def raw(self):
        return self.uncached + self.cached + self.output


def excluded_times(events):
    # Keep an entire mixed-model session out, including pauses of up to an hour.
    other = sorted({int(e.time // STEP) * STEP for e in events if e.kind == "other"})
    blocked = set()
    previous = None
    for t in other:
        first = previous if previous is not None and t - previous <= 3600 else t
        blocked.update(range(first - STEP, t + 2 * STEP, STEP))
        previous = t
    for e in events:
        if e.kind == "target" and (not e.meters or e.plan == "unknown"):
            t = int(e.time // STEP) * STEP
            blocked.update((t - STEP, t, t + STEP))
    return blocked


def measure(events, start, end):
    """Input includes lookback for starting balances and a buffer for mixed models."""
    if not events:
        return [], Counter()
    model = model_of(events)
    blocked = excluded_times(events)
    issues = Counter()
    windows = defaultdict(list)
    for event in events:
        if start <= event.time < end:
            issues[event.kind + " calls"] += event.calls
            if event.kind == "target" and (not event.meters or event.plan == "unknown"):
                issues["unpaired target calls"] += event.calls
        for duration, expiry, used in event.meters:
            windows[duration].append((event, expiry, used))

    result = []
    for duration, readings in windows.items():
        # The expiry can jitter by seconds. Split before rounding call times.
        groups = []
        for event, expiry, used in readings:
            if (
                not groups
                or event.plan != groups[-1][0][0].plan
                or abs(expiry - groups[-1][0][1]) > 20
            ):
                groups.append([])
            groups[-1].append((event, expiry, used))

        prior_expiry = prior_high = None
        segment = 0
        for group in groups:
            expiry = round(median(r[1] for r in group))
            first = group[0][0]
            opening = expiry - duration * 60
            # Never charge an unknown starting percentage to one call.
            if prior_expiry is not None and abs(expiry - prior_expiry) <= 20:
                high = prior_high
            elif abs(first.time - opening) <= 1800:
                high = 0
            else:
                high = None
            segment += 1
            slots = {}
            for event, _, used in group:
                if event.time < start:
                    high = max(high or 0, used)
                    continue
                if event.time >= end:
                    continue
                t = int(event.time // STEP) * STEP
                b = slots.setdefault(
                    t, Bucket(event.plan, METERS[duration], expiry, t, model=model)
                )
                b.end = max(b.end, used)
                if event.kind == "target":
                    b.calls += event.calls
                    b.uncached += event.uncached
                    b.cached += event.cached
                    b.output += event.output

            for t, b in slots.items():
                b.start = high if high is not None else b.end
                if high is None and b.end > 0:
                    b.reason = "unknown opening balance"
                elif t in blocked:
                    b.reason = "mixed or missing meter"
                elif b.plan == "unknown":
                    b.reason = "unknown plan"
                elif b.end > b.start and b.calls == 0:
                    b.reason = "unexplained increase"
                elif b.end < b.start:
                    issues["stale lower readings"] += 1
                b.end = max(b.start, b.end)
                high = b.end
                if b.reason:
                    segment += 1
                b.segment = segment
                if b.reason == "unexplained increase":
                    issues["unmatched " + b.meter + " points"] += b.points
                result.append(b)
            prior_expiry, prior_high = expiry, high

    return sorted(result, key=lambda b: (b.plan, b.meter, b.time, b.window)), issues
