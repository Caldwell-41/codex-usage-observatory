"""Read only usage metadata. The intermediate event stream is private."""

from __future__ import annotations

import gzip
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256

from .models import (
    ALL,
    DEFAULT_MODEL,
    MODELS,
    SHORT_LIMIT,
    SPEEDS,
    STANDARD,
    V1_MODEL,
    V2_MODELS,
)

try:
    from compression import zstd
except ImportError:  # Python < 3.14
    try:
        import zstandard as zstd
    except ImportError:
        zstd = None

UTC = timezone.utc
ASTRA = V1_MODEL
REVIEW = "codex-auto-review"
METERS = {10080: "weekly", 300: "five_hour"}
PLANS = {"plus", "prolite", "pro", "pro_100", "pro_200", "pro_500", "pro_5x", "pro_20x"}
FIELDS = (
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
    "cache_write_input_tokens",
)


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt.replace(tzinfo=dt.tzinfo or UTC).timestamp()


def stamp(t):
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d %H:%M")


def integers(values):
    return all(type(v) is int and 0 <= v <= 10**15 for v in values)


@dataclass(frozen=True)
class Event:
    time: float
    key: str  # local deduplication only, never submitted
    plan: str
    kind: str  # target, excluded (known tier/writes), review, other, reading
    calls: int
    uncached: int
    cached: int
    output: int
    meters: tuple  # (duration, expiry, used_percent)

    model: str = V1_MODEL
    speed: str = "unrecorded"
    writes: int = 0

    @property
    def tracked(self):
        return self.kind in {"target", "excluded"}

    @property
    def context(self):
        # An aggregate from an older device cannot reveal per-request sizes.
        if self.calls != 1:
            return "unknown"
        return "long" if self.uncached + self.cached > SHORT_LIMIT else "short"

    def check(self):
        if (
            not isinstance(self.key, str)
            or len(self.key) != 64
            or any(c not in "0123456789abcdef" for c in self.key)
            or type(self.time) not in (int, float)
            or not math.isfinite(self.time)
            or self.time <= 0
            or self.model not in MODELS
            and (self.tracked or self.model != ALL)
            or self.speed not in SPEEDS
            or self.kind not in {"target", "excluded", "review", "other", "reading"}
            or self.plan not in PLANS | {"unknown"}
            or not integers([self.calls, self.uncached, self.cached, self.output, self.writes])
            or (self.kind == "reading") != (self.calls == 0)
            or self.tracked != bool(self.uncached + self.cached + self.output)
            or not self.tracked
            and (self.writes or self.speed != "unrecorded")
            or self.tracked
            and (self.kind == "target") != (self.speed in STANDARD and not self.writes)
            or len(self.meters) > 2
            or any(len(row) != 3 for row in self.meters)
            or len({r[0] for r in self.meters}) != len(self.meters)
        ):
            raise ValueError("Invalid private event")
        for duration, expiry, used in self.meters:
            if (
                duration not in METERS
                or not integers((duration, expiry, used))
                or used > 100
                or not self.time - 600 <= expiry <= self.time + duration * 60 + 600
            ):
                raise ValueError("Invalid private meter")
        return self


def meter_values(limits):
    rows = []
    for name in ("primary", "secondary"):
        v = limits.get(name) or {}
        minutes = v.get("window_minutes")
        if minutes not in METERS:
            continue
        used, reset = v.get("used_percent"), v.get("resets_at")
        if type(used) not in (int, float) or used != int(used) or type(reset) is not int:
            raise ValueError("Unsupported meter")
        rows.append((minutes, reset, int(used)))
    return tuple(sorted(rows))


def parse_session(path, start, end, issues, target, *, coverage=None):
    previous = model = tier = settings_model = settings_speed = None
    sid = path.name.split(".jsonl")[0]
    fork = False
    opener = open
    if path.suffix == ".zst":
        if zstd is None:
            issues["zstd support unavailable"] += 1
            return
        opener = zstd.open
    elif path.suffix == ".gz":
        opener = gzip.open
    with opener(path, "rb") as stream:
        for line in stream:
            # Skip message bodies, tools and responses before decoding JSON.
            if not any(
                tag in line[:256]
                for tag in (b'"session_meta"', b'"turn_context"', b'"event_msg"', b'"token_count"')
            ):
                continue
            if b'"event_msg"' in line[:160] and not (
                b'"token_count"' in line[:512] or b'"thread_settings_applied"' in line[:512]
            ):
                continue
            try:
                data = json.loads(line)
                item = data["payload"]
                if data["type"] == "session_meta":
                    sid = item.get("id") or sid
                    fork = bool(item.get("forked_from_id"))
                    continue
                if data["type"] == "turn_context":
                    model, tier = item.get("model"), item.get("service_tier")
                    if tier is None and settings_model in (None, model):
                        tier = settings_speed
                    continue
                if data["type"] == "event_msg" and item.get("type") == "thread_settings_applied":
                    # May occur after turn_context. Read only the matching model and tier.
                    settings = item.get("thread_settings") or {}
                    settings_model = settings.get("model")
                    settings_speed = settings.get("service_tier")
                    if settings_model in (None, model):
                        tier = settings_speed
                    continue
                if data["type"] != "event_msg" or item.get("type") != "token_count":
                    continue
                when = timestamp(data["timestamp"])
                info = item.get("info") or {}
                total, last = info.get("total_token_usage"), info.get("last_token_usage")
                prior = previous
                if total:
                    previous = total
                if not start <= when < end:
                    continue
                limits = item.get("rate_limits") or {}
                if limits.get("limit_id") not in (None, "codex"):
                    if total == prior or not total:
                        continue
                    issues["unrecognised meter"] += 1
                    limits = {}
                plan = limits.get("plan_type")
                plan = plan if plan in PLANS else "unknown"
                meters = meter_values(limits)
                kind, selected, speed = "reading", target, "unrecorded"
                uncached = cached = output = writes = 0
                if total and total != prior:
                    kind = "other"
                    in_range = not coverage or coverage[0] <= when < coverage[1]
                    if not last:
                        issues["missing call counts"] += 1
                    elif model == REVIEW:
                        kind = "review"
                    elif model not in MODELS:
                        if in_range:
                            issues["unregistered model calls"] += 1
                    elif target != ALL and model != target:
                        if in_range:
                            issues[f"other model calls / {model}"] += 1
                    elif tier is not None and tier not in SPEEDS | {"default"}:
                        issues["unsupported speed"] += 1
                    else:
                        inp, read, out, reasoning, write = [last.get(k, 0) for k in FIELDS]
                        if (
                            not all(k in last for k in FIELDS[:3])
                            or not integers([inp, read, out, reasoning, write])
                            or read > inp
                            or reasoning > out
                            or not (inp or out)
                        ):
                            issues["invalid token fields"] += 1
                        else:
                            speed = "standard" if tier == "default" else tier or "unrecorded"
                            selected = model
                            uncached, cached, output, writes = inp - read, read, out, write
                            kind = "target" if speed in STANDARD and not writes else "excluded"
                            if speed == "unrecorded":
                                issues["speed not recorded"] += 1
                            if speed not in STANDARD:
                                issues["nonstandard speed"] += 1
                            if writes:
                                issues["nonzero cache writes"] += 1
                            if any(
                                total.get(k, 0) - (prior or {}).get(k, 0) != last.get(k, 0)
                                for k in FIELDS[:3]
                            ) and not (fork and prior is None):
                                issues["cumulative mismatch"] += 1
                elif last and not total:
                    issues["missing cumulative totals"] += 1
                    kind = "other"
                if kind == "reading" and not meters:
                    continue
                # Copies of the same session have the same call key, even across machines.
                # Older exports may lack the tier. Its discovery must not create another call.
                key_kind = "target" if kind == "excluded" else kind
                if key_kind == "target" and selected == V1_MODEL:
                    key_kind = "astra"
                ident = [sid, when, total, key_kind]
                key = sha256(json.dumps(ident, sort_keys=True).encode()).hexdigest()
                yield Event(
                    when,
                    key,
                    plan,
                    kind,
                    int(kind != "reading"),
                    uncached,
                    cached,
                    output,
                    meters,
                    selected,
                    speed,
                    writes,
                ).check()
            except (TypeError, ValueError, AttributeError, KeyError, OverflowError):
                issues["unreadable usage event"] += 1


def collect(roots, imports, start, end, model=DEFAULT_MODEL, *, coverage=None):
    if model != ALL and model not in MODELS:
        raise ValueError("Unsupported model")
    issues = Counter()
    events = {}

    def add(event):
        if event.key in events:
            old = events[event.key]
            if old != event:
                # A legacy device may have missed thread_settings_applied.
                if old.speed == "unrecorded":
                    old, event = event, old
                if (
                    not old.tracked
                    or not event.tracked
                    or event.speed != "unrecorded"
                    or replace(event, speed=old.speed, kind=old.kind) != old
                ):
                    raise ValueError("Conflicting copies of the same event")
                event = old
            issues["duplicate copies"] += 1
        events[event.key] = event

    for root in roots:
        if not root.is_dir():
            raise ValueError("Codex home was not found. Set CODEX_HOME or pass --home.")
        for sub in ("sessions", "archived_sessions"):
            area = root / sub
            if not area.is_dir() or area.is_symlink():
                continue
            for path in sorted(area.rglob("*.jsonl*")):
                if path.is_symlink() or not path.is_file() or path.stat().st_mtime < start:
                    continue
                if not path.name.endswith((".jsonl", ".jsonl.zst", ".jsonl.gz")):
                    issues["unsupported log format"] += 1
                    continue
                for event in parse_session(path, start, end, issues, model, coverage=coverage):
                    add(event)
    for path in imports:
        try:
            with path.open(encoding="utf-8") as stream:
                header = json.loads(next(stream))
                version = header.get("format")
                if version == "private-v1":
                    if "model" in header:
                        raise ValueError("Unexpected model field in legacy export")
                    recorded = V1_MODEL
                elif version in ("private-v2", "private-v3"):
                    recorded = header["model"]
                    if version == "private-v2" and recorded not in V2_MODELS:
                        raise ValueError("Invalid legacy model")
                else:
                    raise ValueError("Expected a private device export")
                if recorded != model:
                    raise ValueError(
                        "Device export model differs from --model. Re-export for the selected model."
                    )
                if not isinstance(header["issues"], dict) or not integers(
                    header["issues"].values()
                ):
                    raise ValueError("Invalid private device export")
                issues.update(header["issues"])
                want_start, want_end = coverage or (start, end)
                a, b = header["start"], header["end"]
                if not (math.isfinite(a) and math.isfinite(b) and a < b):
                    raise ValueError("Invalid private device export")
                if a > want_start or b < want_end:
                    issues["partial import coverage"] += 1
                for line in stream:
                    data = json.loads(line)
                    data["meters"] = tuple(tuple(row) for row in data["meters"])
                    if version == "private-v1":
                        if data.get("kind") == "astra":
                            data["kind"] = "target"
                        if "model" in data:
                            raise ValueError("Unexpected model in legacy record")
                    elif "model" not in data:
                        raise ValueError("Missing device model")
                    if version == "private-v3" and not {"speed", "writes"} <= data.keys():
                        raise ValueError("Invalid private device export")
                    event = Event(**data).check()
                    if not a <= event.time < b:
                        raise ValueError("Device record falls outside its stated coverage")
                    if (model != ALL or not event.tracked) and event.model != model:
                        raise ValueError("Device record differs from the selected model")
                    if start <= event.time < end:
                        add(event)
        except (
            AttributeError,
            TypeError,
            KeyError,
            StopIteration,
            OverflowError,
            json.JSONDecodeError,
            UnicodeError,
            RecursionError,
        ):
            raise ValueError("Invalid private device export") from None
    return sorted(events.values(), key=lambda x: (x.time, x.key)), issues


def save_private(path, events, issues, start, end, model=DEFAULT_MODEL):
    if (model != ALL and model not in MODELS) or any(
        e.model != model and not (model == ALL and e.tracked and e.model in MODELS) for e in events
    ):
        raise ValueError("Export selection differs from the events")
    # Discovery of other registered names is local to the scanner.
    safe = {key: n for key, n in issues.items() if not key.startswith("other model calls / ")}
    with path.open("x", encoding="utf-8") as stream:
        print(
            json.dumps(dict(format="private-v3", model=model, issues=safe, start=start, end=end)),
            file=stream,
        )
        for event in events:
            print(json.dumps(asdict(event), separators=(",", ":")), file=stream)
