"""Synthetic Codex sessions and account-meter boundaries. No actual log data."""

import json
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from test_measurement import WEEK, T, event
from test_submissions import W1, legacy, sample

from usage.collect import collect, parse_session, save_private
from usage.community import analyse
from usage.data import (
    check_addition,
    encode,
    packet,
    path_for,
    review,
    series,
    validate,
)
from usage.meter import measure
from usage.models import ALL, MODELS, V1_MODEL
from usage.report import personal

MONDAY = date(2025, 10, 6)
SOL = "gpt-6.2-sol"


def session(path, calls):
    """Write a stream with tier settings after turn context, as in Codex rollouts."""
    path.parent.mkdir(exist_ok=True)
    records = []
    totals = {}

    def add(t, kind, **fields):
        when = datetime.fromtimestamp(T + 60 * t, timezone.utc).isoformat()
        records.append(json.dumps(dict(timestamp=when, type=kind, payload=fields)))

    add(0, "session_meta", id="private-" + path.stem, cwd="PRIVATE")
    for t, model, pct, tier, tokens, writes in calls:
        add(t, "turn_context", model=model, cwd="PRIVATE")
        add(
            t,
            "event_msg",
            type="thread_settings_applied",
            thread_settings={"model": model, "service_tier": tier, "instructions": "PRIVATE"},
        )
        add(t, "response_item", type="message", text="PRIVATE")
        counts = dict(
            input_tokens=tokens,
            cached_input_tokens=tokens - 10,
            output_tokens=20,
            reasoning_output_tokens=19,
            cache_write_input_tokens=writes,
        )
        for k, v in counts.items():
            totals[k] = totals.get(k, 0) + v
        limits = dict(
            plan_type="plus",
            primary=dict(window_minutes=10080, used_percent=pct, resets_at=T + WEEK),
        )
        add(
            t,
            "event_msg",
            type="token_count",
            rate_limits=limits,
            info=dict(last_token_usage=counts, total_token_usage=totals),
        )
    path.write_text("\n".join(records) + "\n")


class Collection(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "sessions" / "test.jsonl"

    def read(self, model=ALL):
        return collect([self.root], [], T, T + WEEK, model)

    def test_superseded_five_hour_reading_cannot_reopen_reset_or_lose_weekly_data(self):
        old, new = T + 18000, T + 36000
        stream = [
            event(minute, i, hour=(expiry, used))
            for i, (minute, expiry, used) in enumerate(
                [
                    (0, old, 0),
                    (245, old, 40),
                    (300, new, 2),
                    (303, new, 6),
                    (304, old + 6, 41),
                    (306, new - 3, 7),
                    (317, new, 9),
                ]
            )
        ]
        rows, issues = measure(stream, T, T + WEEK, ALL)
        self.assertEqual(sum(b.points for b in rows if b.meter == "five_hour"), 49)
        doc = validate(encode(packet(rows, MONDAY)))
        totals = {k[2]: item for k, item in series(doc)}
        self.assertEqual(totals["weekly"]["points"], 6)
        self.assertEqual(totals["weekly"]["calls"], 7)
        self.assertEqual(totals["five_hour"]["calls"], 6)
        self.assertEqual(totals["five_hour"]["points"], 49)
        self.assertEqual(issues["superseded five_hour readings"], 1)

    def test_partial_and_late_tier_settings_never_admit_fast_calls(self):
        for explicit, applied, late in [
            ("priority", None, False),
            (None, "priority", True),
            ("priority", "default", False),
            ("default", "priority", True),
        ]:
            with self.subTest(explicit=explicit, applied=applied, late=late):
                session(self.path, [(1, SOL, 1, applied, 200, 0)])
                records = list(map(json.loads, self.path.read_text().splitlines()))
                if explicit:
                    records[1]["payload"]["service_tier"] = explicit
                if applied is None:
                    del records[2]["payload"]["thread_settings"]["service_tier"]
                if late:
                    records.append(records.pop(2))
                self.path.write_text("\n".join(map(json.dumps, records)))
                events, _ = self.read()
                self.assertEqual(len(events), 1)
                self.assertNotEqual(events[0].kind, "target")
                if explicit is None or applied is None:
                    self.assertEqual(events[0].speed, "priority")

    def test_bad_meter_on_changed_total_blocks_surrounding_work(self):
        for field, value in (("used_percent", 1.5), ("resets_at", None), ("resets_at", T - 700)):
            with self.subTest(field=field):
                session(
                    self.path,
                    [
                        (1, SOL, 1, "default", 1000, 0),
                        (11, SOL, 2, "default", 900000, 0),
                        (21, SOL, 5, "default", 1000, 0),
                        (100, SOL, 6, "default", 1000, 0),
                    ],
                )
                records = list(map(json.loads, self.path.read_text().splitlines()))
                records[8]["payload"]["rate_limits"]["primary"][field] = value
                self.path.write_text("\n".join(map(json.dumps, records)))
                events, issues = self.read()
                self.assertEqual(issues["unreadable usage event"], 1)
                rows, _ = measure(events, T, T + WEEK, ALL)
                doc = validate(encode(packet(rows, MONDAY)))
                values = next(series(doc))[1]
                self.assertEqual((values["calls"], values["points"]), (1, 1))
                self.assertEqual(events[1].kind, "other")
                self.assertFalse(events[1].meters)

    def test_invalid_call_after_idle_gap_does_not_shift_points_to_a_later_call(self):
        session(
            self.path,
            [
                (1, SOL, 1, "default", 100, 0),
                (90, SOL, 2, "default", 900000, 0),
                (220, SOL, 26, "default", 100, 0),
                (250, SOL, 27, "default", 100, 0),
            ],
        )
        records = list(map(json.loads, self.path.read_text().splitlines()))
        records[8]["payload"]["rate_limits"]["primary"]["used_percent"] = 1.5
        self.path.write_text("\n".join(map(json.dumps, records)))
        rows, _ = measure(self.read()[0], T, T + WEEK, ALL)
        doc = validate(encode(packet(rows, MONDAY)))
        self.assertEqual(next(series(doc))[1]["points"], 2)
        self.assertEqual(doc["spans"][1]["status"], "excluded")

    def test_one_scan_covers_catalogue_and_does_not_pool_rates(self):
        self.assertTrue({V1_MODEL, SOL, "gpt-6.1-terra", "gpt-6-luna"} <= MODELS.keys())
        session(
            self.path,
            [(1 + i * 120, name, i + 1, "default", 110, 0) for i, name in enumerate(MODELS)],
        )
        with patch("usage.collect.parse_session", wraps=parse_session) as scan:
            events, _ = self.read()
            self.assertEqual(scan.call_count, 1)
        rows, _ = measure(events, T, T + WEEK, ALL)
        doc = validate(encode(packet(rows, MONDAY)))
        rates = {k[0]: s["rate"] for k, s in series(doc)}
        self.assertEqual(set(rates), set(MODELS))
        self.assertEqual(rates[V1_MODEL], 115)
        self.assertEqual(rates["gpt-6-luna"], 120)
        self.assertEqual(sum(b.points for b in rows), len(MODELS))
        self.assertEqual(MODELS[V1_MODEL].tokens(0, 3, 0), 3 / 20)
        body, charts = personal(rows, {}, T, T + WEEK, ALL)
        self.assertEqual(len(charts), len(MODELS))
        for name in MODELS:
            self.assertIn(name, body)
            self.assertIn(f"{name}-plus-weekly", charts)

    def test_mixed_devices_share_one_increase_and_never_charge_it_to_either_model(self):
        session(
            self.path, [(1, V1_MODEL, 2, "default", 100, 0), (91, V1_MODEL, 4, "default", 100, 0)]
        )
        session(
            self.path.with_name("other.jsonl"),
            [(92, SOL, 5, "default", 200, 0), (201, SOL, 8, "default", 200, 0)],
        )
        events, warnings = self.read()
        private = self.root / "device.jsonl"
        save_private(private, events, warnings, T, T + WEEK, ALL)
        events, warnings = collect([self.root], [private], T, T + WEEK, ALL)
        self.assertEqual(warnings["duplicate copies"], 4)
        with self.assertRaisesRegex(ValueError, "differs"):
            collect([], [private], T, T + WEEK, SOL)
        rows, issues = measure(events, T, T + WEEK, ALL)
        self.assertEqual(issues["mixed weekly points"], 3)
        doc = validate(encode(packet(rows, MONDAY)))
        spans = doc["spans"]
        self.assertEqual([r["status"] for r in spans], ["isolated", "mixed", "isolated"])
        self.assertEqual({a["model"] for a in spans[1]["activity"]}, {V1_MODEL, SOL})
        self.assertEqual(sum(r["end"] - r["start"] for r in spans), 8)
        rates = {k[0]: v for k, v in series(doc)}
        self.assertEqual({k: v["points"] for k, v in rates.items()}, {V1_MODEL: 2, SOL: 3})
        self.assertIn("3 mixed points", review(doc, {}))
        for one, hidden in ((V1_MODEL, SOL), (SOL, V1_MODEL)):
            subset, errors = self.read(one)
            self.assertEqual(errors["other model calls / " + hidden], 2)
            dest = self.root / (one + ".jsonl")
            save_private(dest, subset, errors, T, T + WEEK, one)
            self.assertNotIn(hidden, dest.read_text())
            solo = packet(measure(subset, T, T + WEEK)[0], MONDAY)
            self.assertNotIn(hidden, encode(solo).decode())
            self.assertEqual(next(series(solo))[1], rates[one])

    def test_switches_within_one_session_and_unregistered_names(self):
        session(
            self.path,
            [
                (0, V1_MODEL, 1, "default", 99, 0),
                (91, SOL, 3, "default", 99, 0),
                (92, V1_MODEL, 5, "default", 99, 0),
                (171, "PRIVATE-free-text", 7, "priority", 99, 0),
                (252, SOL, 9, None, 99, 0),
            ],
        )
        events, issues = self.read()
        self.assertEqual(issues["unregistered model calls"], 1)
        self.assertEqual(issues["speed not recorded"], 1)
        dest = self.root / "private.jsonl"
        save_private(dest, events, issues, T, T + WEEK, ALL)
        doc = validate(encode(packet(measure(events, T, T + WEEK, ALL)[0], MONDAY)))
        self.assertNotIn("PRIVATE", encode(doc).decode() + dest.read_text())
        self.assertEqual([r["status"] for r in doc["spans"]], ["isolated", "mixed", "isolated"])
        self.assertEqual(doc["spans"][-1]["activity"][0]["speed"], "unrecorded")
        self.assertEqual([s["points"] for k, s in series(doc)], [1, 2])

    def test_size_bands_include_cache_and_are_never_used_as_subscription_multipliers(self):
        session(self.path, [(1, SOL, 1, "default", 272000, 0), (2, SOL, 2, "default", 272001, 0)])
        events, _ = self.read()
        doc = validate(encode(packet(measure(events, T, T + WEEK, ALL)[0], MONDAY)))
        spans = doc["spans"]
        self.assertEqual(len(spans), 1)
        self.assertEqual(
            {a["context"]: a["cached"] for a in spans[0]["activity"]},
            {"short": 271990, "long": 271991},
        )
        metrics = next(series(doc))[1]
        self.assertEqual(metrics["rate"], (20 * 20 + 543981 + 100 * 40) / 20 / 2)
        self.assertEqual(metrics["raw"], (544001 + 40) / 2)

    def test_tier_probe_and_writes_are_retained_without_affecting_standard_rate(self):
        session(
            self.path,
            [
                (0, SOL, 1, "default", 100, 0),
                (90, SOL, 4, "priority", 100, 0),
                (180, SOL, 8, "default", 100, 3),
                (270, SOL, 10, "default", 100, 0),
            ],
        )
        events, issues = self.read()
        self.assertEqual(issues["nonstandard speed"], 1)
        self.assertEqual(issues["nonzero cache writes"], 1)
        self.assertEqual(
            [e.speed for e in events], ["standard", "priority", "standard", "standard"]
        )
        doc = validate(encode(packet(measure(events, T, T + WEEK, ALL)[0], MONDAY)))
        self.assertEqual(
            [r["status"] for r in doc["spans"]], ["isolated", "excluded", "excluded", "isolated"]
        )
        self.assertEqual(sum(a["writes"] for r in doc["spans"] for a in r["activity"]), 3)
        self.assertEqual(next(series(doc))[1]["points"], 3)

    def test_mixed_only_week_can_be_saved_without_an_invented_rate(self):
        session(self.path, [(1, V1_MODEL, 2, "default", 100, 0), (2, SOL, 3, "default", 100, 0)])
        rows, issues = measure(self.read()[0], T, T + WEEK, ALL)
        doc = validate(encode(packet(rows, MONDAY)))
        self.assertEqual(list(series(doc)), [])
        self.assertEqual(analyse({(str(MONDAY), "person", ALL): doc}, 10)[0], [])
        self.assertIn("no isolated", personal(rows, issues, T, T + WEEK, ALL)[0])

    def test_flat_reading_does_not_change_intervals_between_selections(self):
        session(self.path, [(i * 20, SOL, i + 1, "default", 150 + i * i, 0) for i in range(9)])
        records = self.path.read_text().splitlines()
        extra = json.loads(records[4])
        extra["timestamp"] = datetime.fromtimestamp(T + 600, timezone.utc).isoformat()
        records.insert(5, json.dumps(extra))
        self.path.write_text("\n".join(records) + "\n")
        rates = []
        for choice in (ALL, SOL):
            rows, issues = measure(self.read(choice)[0], T, T + WEEK, choice)
            self.assertEqual(len(rows), 10)
            body, _ = personal(rows, issues, T, T + WEEK, choice)
            rates.append(next(line for line in body.splitlines() if "Raw per 1%" in line))
        self.assertEqual(rates[0], rates[1])

    def test_scoped_diagnostics_are_rebuilt_after_import_and_deduplication(self):
        session(
            self.path,
            [
                (1, SOL, 1, None, 100, 0),
                (35, SOL, 2, None, 100, 0),
                (90, SOL, 7, "priority", 100, 5),
            ],
        )
        exported, checks = self.read()
        self.assertEqual(checks["speed not recorded"], 2)
        src = self.root / "device.jsonl"
        save_private(src, exported, checks, T, T + WEEK, ALL)
        # Simulate the whole-device warning counters in an earlier v3 header.
        lines = src.read_text().splitlines()
        header = json.loads(lines[0])
        header["issues"] = dict(checks, **{"unreadable usage event": 2})
        lines[0] = json.dumps(header)
        src.write_text("\n".join(lines))
        for roots in ([], [self.root]):
            _, warnings = collect(roots, [src], T, T + WEEK, ALL, coverage=(T + 1800, T + 3600))
            self.assertEqual(warnings["speed not recorded"], 1)
            self.assertEqual(warnings["nonstandard speed"], 0)
            self.assertEqual(warnings["nonzero cache writes"], 0)
            self.assertEqual(warnings["unreadable usage event"], 0)
            self.assertEqual(warnings["source warnings (entire device export)"], 2)

    def test_model_discovery_does_not_count_lookback_or_lookahead(self):
        session(
            self.path,
            [
                (1, SOL, 1, "default", 100, 0),
                (35, SOL, 4, "default", 100, 0),
                (91, SOL, 7, "default", 100, 0),
            ],
        )
        events, issues = collect(
            [self.root], [], T, T + WEEK, V1_MODEL, coverage=(T + 1800, T + 3600)
        )
        self.assertEqual(len(events), 3)
        self.assertEqual(issues["other model calls / " + SOL], 1)

    def test_old_exports_need_matching_selection_and_bad_input_stops_cleanly(self):
        session(self.path, [(1, V1_MODEL, 2, "default", 100, 0)])
        events, issues = self.read(V1_MODEL)
        f = self.root / "private.jsonl"
        save_private(f, events, issues, T, T + WEEK)
        header, event = [json.loads(line) for line in f.read_text().splitlines()]
        header["format"] = "private-v2"
        del event["speed"], event["writes"]
        f.write_text(json.dumps(header) + "\n" + json.dumps(event))
        imported, warnings = collect([], [f], T - 86400, T + WEEK + 3600, coverage=(T, T + WEEK))
        self.assertEqual(imported[0].speed, "unrecorded")
        # The known tier from a fresh scan wins over the legacy copy of the same event.
        overlap, checks = collect([self.root], [f], T, T + WEEK)
        self.assertEqual(overlap, events)
        self.assertEqual(checks["duplicate copies"], 1)
        self.assertFalse(warnings["partial import coverage"])
        self.assertTrue(collect([], [f], T, T + WEEK + 1)[1]["partial import coverage"])
        with self.assertRaisesRegex(ValueError, "differs"):
            collect([], [f], T, T + WEEK, ALL)
        for bad in [
            json.dumps({"format": "private-v2", "model": V1_MODEL}),
            json.dumps(header) + "\n" + json.dumps(dict(event, extra="PRIVATE")),
            json.dumps(header) + "\n" + json.dumps(dict(event, meters=[[]])),
        ]:
            f.write_text(bad)
            with self.assertRaisesRegex(ValueError, "Invalid private"):
                collect([], [f], T, T + WEEK)


class PublicContract(TestCase):
    def test_only_one_path_for_any_mode_and_legacy_additions_blocked(self):
        new = sample()
        other = sample(model=SOL, amount=240000)
        self.assertEqual(path_for(new, 77), path_for(other, 77))
        for old in (legacy(1), legacy(2)):
            self.assertEqual(validate(encode(old)), old)
            with self.assertRaisesRegex(ValueError, "require v4"):
                check_addition(path_for(old, 77), encode(old), 77, {})
        with self.assertRaisesRegex(ValueError, "already exist"):
            check_addition(
                path_for(sample(model=SOL), 88),
                encode(sample(model=SOL)),
                88,
                {(W1, "other", V1_MODEL): legacy(1)},
            )

    def test_nested_fields_and_claimed_attribution_are_verified(self):
        source = sample()
        for key, value in [
            ("model", "SECRET"),
            ("speed", "priority"),
            ("speed", {}),
            ("context", "long"),
            ("writes", True),
            ("session_id", "123"),
            ("writes", 1),
            ("context", "other"),
            ("output", -10),
            ("model", []),
        ]:
            doc = deepcopy(source)
            doc["spans"][0]["activity"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(encode(doc))
        for edit in ("mixed", "duplicate", "multiple"):
            doc = deepcopy(source)
            span = doc["spans"][0]
            if edit == "mixed":
                span["status"] = "mixed"
            elif edit == "duplicate":
                span["activity"] *= 2
            else:
                span["activity"].insert(0, dict(span["activity"][0], model=SOL))
            with self.assertRaises(ValueError):
                validate(encode(doc))
