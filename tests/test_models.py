"""Compatibility, privacy and cross-model boundaries using invented measurements."""

import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from test_measurement import T, jsonl
from test_submissions import W1, W2, legacy, sample

from usage.collect import collect, save_private
from usage.community import analyse, report
from usage.data import (
    check_addition,
    encode,
    history,
    packet,
    participant,
    path_for,
    review,
    series,
    validate,
)
from usage.meter import measure
from usage.models import DEFAULT_MODEL, MODELS, V1_MODEL, Weights
from usage.report import describe
from usage.stats import sums

OTHER = "gpt-6.2-astra"


class ModelTests(TestCase):
    def test_registry_supports_default_and_safe_model_paths(self):
        from math import isfinite

        self.assertIn(DEFAULT_MODEL, MODELS)
        self.assertIn(V1_MODEL, MODELS)
        for model, weights in MODELS.items():
            self.assertRegex(model, r"^[a-z0-9]+(?:[.-][a-z0-9]+)*$")
            self.assertTrue(all(isfinite(w) and w > 0 for w in weights))

    def test_duplicate_in_legacy_path_stops_publication_before_upload(self):
        from usage.publish import publish

        def fake(endpoint, data=None, **options):
            self.assertIsNone(data)
            if endpoint == "user":
                return {"login": "tester", "id": 5}
            if endpoint.endswith("/heads/main"):
                return {"object": {"sha": "abc"}}
            if "/git/trees/" in endpoint:
                return {"truncated": False, "tree": [{"path": path_for(legacy(2, OTHER), 5)}]}
            return None

        with self.assertRaisesRegex(ValueError, "Refresh and prepare"):
            publish(encode(sample()), {}, "tester", fake)

    def test_selected_id_drives_collection_export_and_public_payload(self):
        with TemporaryDirectory() as root:
            root = Path(root)
            (root / "sessions").mkdir()
            (root / "sessions/test.jsonl").write_text(jsonl().replace(V1_MODEL, OTHER))
            wrong, _ = collect([root], [], T, T + 900, V1_MODEL)
            self.assertFalse(any(e.kind == "target" for e in wrong))
            events, warnings = collect([root], [], T, T + 900, OTHER)
            export = root / "private.jsonl"
            save_private(export, events, warnings, T, T + 900, OTHER)
            self.assertIn(OTHER, export.read_text())
            with self.assertRaisesRegex(ValueError, "differs"):
                collect([], [export], T, T + 900, V1_MODEL)
            imported, _ = collect([], [export], T, T + 900, OTHER)
            rows, _ = measure(imported, T, T + 900)
            doc = validate(encode(packet(rows, date(2025, 10, 6))))
            self.assertEqual(doc["spans"][0]["activity"][0]["model"], OTHER)
            self.assertEqual(doc["schema"], 4)
            for private in (
                "sensitive-session",
                "PRIVATE",
                "1970",
                "00:00:00",
                "device",
                "issues",
                events[0].key,
            ):
                self.assertNotIn(private, encode(doc).decode())
            text, graphs = describe(rows, warnings, T, T + 900)
            self.assertIn(OTHER, text)
            self.assertIn(OTHER, next(iter(graphs.values())))
            self.assertNotIn(V1_MODEL, text)
            self.assertNotIn(V1_MODEL, next(iter(graphs.values())))
            with self.assertRaisesRegex(ValueError, "one supported model"):
                measure(imported + wrong, T, T + 900)

    def test_legacy_device_is_pinned_and_deduplicates(self):
        with TemporaryDirectory() as root:
            root = Path(root)
            (root / "sessions").mkdir()
            (root / "sessions/a.jsonl").write_text(jsonl())
            events, issues = collect([root], [], T, T + 900, V1_MODEL)
            export = root / "device.jsonl"
            save_private(export, events, issues, T, T + 900, V1_MODEL)
            records = [json.loads(line) for line in export.read_text().splitlines()]
            records[0]["format"] = "private-v1"
            for r in records:
                del r["model"]
                r.pop("speed", None)
                r.pop("writes", None)
                if r.get("kind") == "target":
                    r["kind"] = "astra"
            export.write_text("".join(json.dumps(x) + "\n" for x in records))
            both, _ = collect([root], [export], T, T + 900, V1_MODEL)
            self.assertEqual(both, events)
            with self.assertRaises(ValueError):
                collect([], [export], T, T + 900, OTHER)

    def test_placeholder_model_uses_its_own_weights_in_both_reports(self):
        future = "synthetic.test-model"
        with patch.dict(MODELS, {future: Weights(4, 1, 8)}), TemporaryDirectory() as root:
            root = Path(root)
            (root / "sessions").mkdir()
            (root / "sessions/a.jsonl").write_text(jsonl().replace(V1_MODEL, future))
            events, _ = collect([root], [], T, T + 900, future)
            rows, _ = measure(events, T, T + 900)
            self.assertEqual(sums(rows)["rate"], 70)
            doc = validate(encode(packet(rows, date(2025, 10, 6))))
            key, metrics = next(series(doc))
            self.assertEqual(key, (future, "prolite", "weekly"))
            self.assertEqual(metrics["rate"], 70)
            self.assertIn("0.25 × cached input + 2 × output", describe(rows, {}, T, T + 900)[0])
        with self.assertRaises(ValueError):
            validate(encode(doc))

    def test_history_v1_and_v2_one_contributor_two_models(self):
        a = legacy(1)
        b = legacy(2, OTHER, amount=300000)
        with TemporaryDirectory() as root:
            root = Path(root)
            for item in (a, b):
                path = root / path_for(item, 32)
                path.parent.mkdir(parents=True, exist_ok=True)
                with self.assertRaisesRegex(ValueError, "require v4"):
                    check_addition(path_for(item, 32), encode(item), 32, history(root))
                path.write_bytes(encode(item))
            index = history(root)
            self.assertEqual(len(index), 2)
            self.assertIn(V1_MODEL, report(index))
            self.assertIn(OTHER, report(index))
            # A single v4 file cannot overlap any legacy week for this contributor.
            replacement = sample(amount=800000)
            with self.assertRaisesRegex(ValueError, "Already submitted"):
                check_addition(path_for(replacement, 32), encode(replacement), 32, index)
            with self.assertRaises(ValueError):
                validate(encode(dict(b, schema=1)))
            with self.assertRaises(ValueError):
                check_addition(path_for(replacement, 32), encode(b), 32, {})
            with self.assertRaises(ValueError):
                check_addition(path_for(sample(), 33), encode(sample(model=OTHER)), 33, index)

    def test_switch_does_not_create_a_price_signal_or_outlier(self):
        data = {}
        for i in range(12):
            who = participant(i + 1)
            data[W1, who, V1_MODEL] = sample(W1, 100000 + i)
            data[W2, who, OTHER] = sample(W2, 900000 + i, OTHER)
        rows, _ = analyse(data, 500)
        self.assertEqual([r["paired"] for r in rows], [0, 0])
        self.assertNotIn("unusually", review(sample(), data))
        self.assertIn("unusually", review(sample(amount=700000), data))
        self.assertIn(DEFAULT_MODEL, MODELS)
