import gzip
import json
from datetime import datetime, timezone
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.etree import ElementTree

from usage.collect import ASTRA, Event, collect, save_private, timestamp, zstd
from usage.meter import Bucket, measure
from usage.report import chart
from usage.stats import rate, sums, work_hours

T = int(timestamp("2025-10-06T00:00Z"))
WEEK = 604800


def event(minute, used, *, kind="target", reset=T + WEEK, hour=None, model_plan="plus", calls=1):
    meters = [(10080, reset, used)]
    if hour:
        meters.append((300, *hour))
    tokens = (50, 100, 9) if kind == "target" else (0, 0, 0)
    return Event(T + minute * 60, "a" * 64, model_plan, kind, calls, *tokens, tuple(meters))


def jsonl():
    def line(minute, kind, payload):
        dt = datetime.fromtimestamp(T + minute * 60, timezone.utc).isoformat()
        return json.dumps(dict(timestamp=dt, type=kind, payload=payload)) + "\n"

    def reading(t, used, total):
        usage = dict(
            input_tokens=100,
            cached_input_tokens=80,
            output_tokens=15,
            reasoning_output_tokens=8,
            cache_write_input_tokens=0,
        )
        info = dict(
            last_token_usage=usage, total_token_usage={k: v * total for k, v in usage.items()}
        )
        primary = dict(window_minutes=10080, used_percent=used, resets_at=T + WEEK)
        return line(
            t,
            "event_msg",
            dict(
                type="token_count",
                info=info,
                rate_limits=dict(plan_type="prolite", primary=primary),
            ),
        )

    return (
        line(
            0, "session_meta", dict(id="sensitive-session", forked_from_id="private", cwd="PRIVATE")
        )
        + line(0, "turn_context", dict(model=ASTRA))
        + line(0, "response_item", dict(text="PRIVATE PROMPT"))
        + reading(1, 0, 101)
        + reading(1, 0, 101)
        + reading(4, 1, 101)
        + reading(12, 2, 102)
    )


class ReadLogs(TestCase):
    def test_dedup_archives_fork_and_private_round_trip(self):
        with TemporaryDirectory() as root:
            root = Path(root)
            for name in ("archived_sessions", "sessions"):
                (root / name).mkdir()
            text = jsonl().encode()
            (root / "archived_sessions/fork.jsonl.gz").write_bytes(gzip.compress(text))
            (root / "sessions/copy.jsonl").write_bytes(text)
            if zstd:
                (root / "sessions/session.jsonl.zst").write_bytes(zstd.compress(text))
            events, issues = collect([root], [], T, T + 900)
            self.assertEqual(sum(e.calls for e in events), 2)
            self.assertEqual(issues["cumulative mismatch"], 0)
            path = root / "device.jsonl"
            save_private(path, events, issues, T, T + 900)
            self.assertNotIn("PRIVATE", path.read_text())
            self.assertNotIn("sensitive-session", path.read_text())
            combined, _ = collect([root], [path], T, T + 900)
            self.assertEqual(combined, events)
            rows, counts = measure(combined, T, T + 900)
            self.assertEqual([b.points for b in rows], [1, 1])
            self.assertEqual(sums(rows)["raw"], 230)
            self.assertEqual(sums(rows)["weighted"], 198)

    def test_missing_speed_counts_as_assumed_fast_is_excluded(self):
        with TemporaryDirectory() as root:
            root = Path(root)
            (root / "sessions").mkdir()
            (root / "sessions/a.jsonl").write_text(
                jsonl().replace('"model":', '"service_tier":"fast","model":')
            )
            events, issues = collect([root], [], T, T + 900)
            self.assertEqual(sum(e.kind == "target" for e in events), 0)
            self.assertEqual(sum(e.kind == "excluded" for e in events), 2)

    def test_nonzero_writes_quarantined(self):
        with TemporaryDirectory() as root:
            root = Path(root)
            (root / "sessions").mkdir()
            (root / "sessions/a.jsonl").write_text(
                jsonl().replace('"cache_write_input_tokens": 0', '"cache_write_input_tokens": 1')
            )
            _, issues = collect([root], [], T, T + 900)
            self.assertEqual(issues["nonzero cache writes"], 2)


class Meters(TestCase):
    def test_stale_reading_two_machines_and_reset_inside_ten_minutes(self):
        events = [
            event(0, 1),
            event(2, 1, reset=T + WEEK + 4),
            event(12, 0),
            event(14, 2, reset=T + WEEK + 14 * 60),
            event(16, 3, reset=T + WEEK + 14 * 60),
        ]
        rows, issues = measure(events, T, T + 1200)
        self.assertEqual([(r.calls, r.points) for r in rows], [(2, 1), (1, 0), (2, 3)])
        self.assertEqual(issues["stale lower readings"], 1)

    def test_meters_move_independently_with_known_opening_balance(self):
        events = [
            event(0, 3, hour=(T + 18000, 50)),
            event(10, 5, hour=(T + 18000, 95)),
            event(21, 6, hour=(T + 21 * 60 + 18000, 3)),
        ]
        rows, _ = measure(events, T + 600, T + 1800)
        self.assertEqual([r.points for r in rows if r.meter == "weekly"], [2, 1])
        self.assertEqual([r.points for r in rows if r.meter == "five_hour"], [45, 3])

    def test_unknown_start_is_not_charged_and_review_movement_is_flagged(self):
        rows, issues = measure(
            [event(60, 60), event(70, 61, kind="review"), event(80, 62)], T, T + 6000
        )
        self.assertEqual(
            [r.reason for r in rows], ["unknown opening balance", "unexplained increase", ""]
        )
        self.assertEqual(rows[-1].points, 1)
        self.assertEqual(issues["unmatched weekly points"], 1)

    def test_whole_mixed_period_removed_and_no_charge_across_gap(self):
        events = [event(i, i // 10) for i in range(0, 110, 10)]
        events[2] = event(20, 2, kind="other")
        events[8] = event(80, 8, kind="other")
        rows, _ = measure(events, T, T + 7200)
        retained = [r for r in rows if not r.reason]
        self.assertEqual([r.points for r in retained], [0, 1])
        self.assertNotEqual(retained[0].segment, retained[-1].segment)

    def test_price_equivalence_and_thin_intervals(self):
        rows = [
            Bucket("plus", "weekly", 1, T, 0, 1, 1, 100, 0, 0),
            Bucket("plus", "weekly", 1, T + 1, 1, 2, 1, 0, 2000, 0),
            Bucket("plus", "weekly", 1, T + 2, 2, 3, 1, 0, 0, 20),
        ]
        self.assertEqual([r.weighted for r in rows], [100] * 3)
        self.assertIsNone(rate(rows, Random(7), 200)["ci"])
        ElementTree.fromstring(chart("plus", "weekly", [("2025-10-06", 1, 100, (90, 110))]))

    def test_hours_count_overlap_once_with_us_after_gmt_midnight(self):
        # During December, Friday afternoon in California continues into Saturday GMT.
        times = ["2025-12-12T10:00", "2025-12-12T15:00", "2025-12-13T00:30", "2025-12-13T02:00"]
        rows = [Bucket("plus", "weekly", 1, timestamp(t), 0, 1, 1, 100) for t in times]
        groups, _ = work_hours(rows, Random(3), 100)
        if not groups:
            self.skipTest("No timezone database")
        self.assertEqual(
            [groups[n]["points"] for n in ("UK only", "US only", "Both", "Neither", "Either")],
            [1, 1, 1, 1, 3],
        )
