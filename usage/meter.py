"""Pair new calls with account-wide counter increments before filtering."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from statistics import median

from .collect import METERS, stamp
from .models import ALL, MODELS, V1_MODEL, model_of

STEP = 600
EXPIRY_JITTER = 20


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
    # Keep one meter change per account, even with multiple models in this slot.
    activity: dict = field(default_factory=dict)

    def record(self, event):
        if event.kind == "other":
            self.reason = "unselected or invalid activity"
        if not event.tracked:
            return
        if event.kind == "excluded" and not self.reason:
            self.reason = "nonstandard speed or cache writes"
        if not self.calls:
            self.model = event.model
        elif self.model != event.model:
            self.model = ALL
        self.calls += event.calls
        self.uncached += event.uncached
        self.cached += event.cached
        self.output += event.output
        key = event.model, event.speed, event.context
        self.activity.setdefault(key, Counter()).update(
            calls=event.calls,
            uncached=event.uncached,
            cached=event.cached,
            writes=event.writes,
            output=event.output,
        )

    @property
    def day(self):
        return stamp(self.time)[:10]

    @property
    def points(self):
        return self.end - self.start

    @property
    def weighted(self):
        if not self.calls:
            return 0
        return MODELS[self.model].tokens(self.uncached, self.cached, self.output)

    @property
    def raw(self):
        return self.uncached + self.cached + self.output


def excluded_times(events, model):
    # Keep an entire mixed-model session out, including pauses of up to an hour.
    other = sorted(
        {
            int(e.time // STEP) * STEP
            for e in events
            if e.kind in {"other", "excluded"} or (e.kind == "target" and e.model != model)
        }
    )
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


def measure(events, start, end, model=None):
    """Input includes lookback for starting balances and a buffer for mixed models."""
    if not events:
        return [], Counter()
    if model != ALL:
        selected = model_of(events)
        if model is not None and selected != model:
            raise ValueError("Wrong model selection")
        model = selected
    observed = {e.model for e in events if e.tracked}
    blocked = {name: excluded_times(events, name) for name in observed}
    issues = Counter()
    windows = defaultdict(list)
    missing = []
    for event in events:
        if not event.meters and event.kind in {"other", "target", "excluded"}:
            missing.append(event.time)
        if start <= event.time < end:
            issues[event.kind + " calls"] += event.calls
            if event.tracked:
                issues["recorded calls / " + event.model] += event.calls
            if event.kind == "target" and (not event.meters or event.plan == "unknown"):
                issues["unpaired target calls"] += event.calls
        for duration, expiry, used in event.meters:
            windows[duration].append((event, expiry, used))

    result = []
    for duration, readings in windows.items():
        # A delayed copy from a closed window must never restart its successor at zero.
        # Discard it only on this meter. Another meter on the same event can still be current.
        groups = []
        closed = set()
        for event, expiry, used in readings:
            if groups:
                previous = groups[-1][0][1]
                if abs(expiry - previous) > EXPIRY_JITTER:
                    if any(abs(expiry - old) <= EXPIRY_JITTER for old in closed):
                        if start <= event.time < end:
                            issues[f"superseded {METERS[duration]} readings"] += 1
                        continue
                    closed.add(previous)
                    groups.append([])
                elif event.plan != groups[-1][0][0].plan:
                    groups.append([])
            else:
                groups.append([])
            groups[-1].append((event, expiry, used))

        # A missing reading can also span a long idle gap. The next balance on each
        # meter is uncertain unless a new window opened in the meantime.
        gaps = iter(missing)
        gap = next(gaps, None)
        prior_expiry = prior_high = None
        segment = 0
        for group in groups:
            expiry = round(median(r[1] for r in group))
            first = group[0][0]
            opening = expiry - duration * 60
            # Never charge an unknown starting percentage to one call.
            if prior_expiry is not None and abs(expiry - prior_expiry) <= EXPIRY_JITTER:
                high = prior_high
            elif abs(first.time - opening) <= 1800:
                high = 0
            else:
                high = None
            segment += 1
            slots = {}
            for event, _, used in group:
                uncertain = False
                while gap is not None and gap <= event.time:
                    uncertain = gap >= opening - EXPIRY_JITTER
                    gap = next(gaps, None)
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
                b.record(event)
                if uncertain and not b.reason:
                    b.reason = "mixed or missing meter"

            previous_model = None
            for t, b in slots.items():
                b.start = high if high is not None else b.end
                if high is None and b.end > 0:
                    b.reason = "unknown opening balance"
                elif b.plan == "unknown":
                    b.reason = "unknown plan"
                elif b.calls and b.model == ALL and b.reason != "unselected or invalid activity":
                    b.reason = "mixed models"
                elif b.calls and not b.reason and t in blocked[b.model]:
                    b.reason = "mixed or missing meter"
                elif not b.reason and b.end > b.start and b.calls == 0:
                    b.reason = "unexplained increase"
                elif b.end < b.start:
                    issues["stale lower readings"] += 1
                b.end = max(b.start, b.end)
                high = b.end
                if b.reason or b.calls and previous_model and previous_model != b.model:
                    segment += 1
                if b.calls:
                    previous_model = b.model
                b.segment = segment
                if b.reason == "mixed models":
                    issues["mixed " + b.meter + " points"] += b.points
                elif b.reason and b.calls:
                    issues["other excluded " + b.meter + " points"] += b.points
                if b.reason == "unexplained increase":
                    issues["unmatched " + b.meter + " points"] += b.points
                result.append(b)
            prior_expiry, prior_high = expiry, high

    return sorted(result, key=lambda b: (b.plan, b.meter, b.time, b.window)), issues
