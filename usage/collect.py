"""Read only usage metadata. The intermediate event stream is private."""

from __future__ import annotations

import gzip
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256

try:
    from compression import zstd
except ImportError:  # Python < 3.14
    try:
        import zstandard as zstd
    except ImportError:
        zstd = None

UTC = timezone.utc
ASTRA = "gpt-6.3-astra"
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
    kind: str  # astra, review, other, reading
    calls: int
    uncached: int
    cached: int
    output: int
    meters: tuple  # (duration, expiry, used_percent)

    def check(self):
        if (
            not isinstance(self.key, str)
            or len(self.key) != 64
            or not math.isfinite(self.time)
            or self.kind not in {"astra", "review", "other", "reading"}
            or self.plan not in PLANS | {"unknown"}
            or not integers([self.calls, self.uncached, self.cached, self.output])
            or (self.kind == "reading") != (self.calls == 0)
            or (self.kind != "astra" and any((self.uncached, self.cached, self.output)))
            or len(self.meters) > 2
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


def parse_session(path, start, end, issues):
    previous = model = speed = None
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
            if b'"event_msg"' in line[:160] and b'"token_count"' not in line[:512]:
                continue
            try:
                data = json.loads(line)
                item = data["payload"]
                if data["type"] == "session_meta":
                    sid = item.get("id") or sid
                    fork = bool(item.get("forked_from_id"))
                    continue
                if data["type"] == "turn_context":
                    model, speed = item.get("model"), item.get("service_tier")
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
                kind = "reading"
                uncached = cached = output = 0
                if total and total != prior:
                    if not last:
                        issues["missing call counts"] += 1
                        kind = "other"
                    elif model == REVIEW:
                        kind = "review"
                    elif model != ASTRA or speed not in (None, "default", "standard"):
                        kind = "other"
                    else:
                        inp, read, out, reasoning, writes = [last.get(k, 0) for k in FIELDS]
                        if (
                            not all(k in last for k in FIELDS[:3])
                            or not integers([inp, read, out, reasoning, writes])
                            or read > inp
                            or reasoning > out
                            or not (inp or out)
                        ):
                            issues["invalid token fields"] += 1
                            kind = "other"
                        elif writes:
                            issues["nonzero cache writes"] += 1
                            kind = "other"
                        else:
                            kind = "astra"
                            uncached, cached, output = inp - read, read, out
                            if speed is None:
                                issues["speed not recorded"] += 1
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
                ident = [sid, when, total, kind]
                key = sha256(json.dumps(ident, sort_keys=True).encode()).hexdigest()
                yield Event(
                    when, key, plan, kind, int(kind != "reading"), uncached, cached, output, meters
                ).check()
            except (TypeError, ValueError, AttributeError, KeyError, OverflowError):
                issues["unreadable usage event"] += 1


def collect(roots, imports, start, end):
    issues = Counter()
    events = {}

    def add(event):
        if event.key in events:
            if events[event.key] != event:
                raise ValueError("Conflicting copies of the same event")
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
                for event in parse_session(path, start, end, issues):
                    add(event)
    for path in imports:
        with path.open(encoding="utf-8") as stream:
            header = json.loads(next(stream, "{}"))
            if header.get("format") != "private-v1":
                raise ValueError("Expected a private export, not a public submission")
            issues.update(header["issues"])
            if header["start"] > start or header["end"] < end:
                issues["partial import coverage"] += 1
            for line in stream:
                data = json.loads(line)
                data["meters"] = tuple(tuple(row) for row in data["meters"])
                event = Event(**data).check()
                if start <= event.time < end:
                    add(event)
    return sorted(events.values(), key=lambda x: (x.time, x.key)), issues


def save_private(path, events, issues, start, end):
    with path.open("x", encoding="utf-8") as stream:
        print(
            json.dumps(dict(format="private-v1", issues=issues, start=start, end=end)), file=stream
        )
        for event in events:
            print(json.dumps(asdict(event), separators=(",", ":")), file=stream)
