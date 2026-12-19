"""Synthetic dates, account coverage and rolling comparisons."""

from contextlib import redirect_stdout
from datetime import date, datetime, timezone
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json

import observatory
from test_submissions import sample
from usage.community import summary
from usage.data import (
    DAY, check_addition, dates, encode, history, key_for, participant, path_for, validate,
)
from usage.gallery import artifacts
from usage.publish import publish

START = date(2025, 12, 3)  # Wednesday
WHO = participant(42)


def period(start=START, length=21, rates=None):
    doc = sample(str(start))
    template = doc["spans"][0]
    doc["days"] = list(range(length))
    doc["spans"] = []
    for i in range(length):
        amount = rates[i] if rates else 1000 + i
        row = dict(template, day=i, window=1 + i // 7, start=10 * (i % 7), end=10 * (i % 7 + 1))
        row["activity"] = [dict(template["activity"][0], uncached=10 * amount)]
        doc["spans"].append(row)
    return validate(encode(doc))


def index(*docs):
    return {key_for(doc, WHO): doc for doc in docs}


class RollingDates(TestCase):
    def test_any_day_then_four_days_later_then_repeat(self):
        args = observatory.parser().parse_args(["prepare", "--github-id", "42"])
        today = START + 21 * DAY
        selected = observatory.contribution_dates(args, today, {})
        self.assertEqual(selected, dates(period()))
        accepted = index(period())
        self.assertEqual(observatory.contribution_dates(args, today, accepted), [])
        new = observatory.contribution_dates(args, today + 4 * DAY, accepted)
        self.assertEqual(new, [today + i * DAY for i in range(4)])
        for n in (0, 22):
            args.days = n
            with self.assertRaises(ValueError):
                observatory.contribution_dates(args, today, {})
        args.days = 1
        self.assertEqual(observatory.contribution_dates(args, today, {}), [today - DAY])

    def test_invalid_dates_gaps_and_reset_boundaries(self):
        doc = period()
        for offsets in ([], [0, 21], [0, False], [1, 2], [0, 0], [0, 2, 1], [0, 2], "012"):
            with self.subTest(offsets=offsets), self.assertRaises(ValueError):
                validate(encode(dict(doc, days=offsets)))
        today = datetime.now(timezone.utc).date()
        with self.assertRaises(ValueError):
            validate(encode(dict(doc, start=str(today - 20 * DAY))))
        self.assertEqual(dates(validate(encode(dict(doc, start=str(today - 21 * DAY)))))[-1], today - DAY)
        doc["spans"] = doc["spans"][:2]
        doc["spans"][1]["day"] = 7
        validate(encode(doc))
        doc["spans"][1]["day"] = 8
        with self.assertRaisesRegex(ValueError, "Weekly window"):
            validate(encode(doc))

    def test_history_and_gate_reject_intersecting_dates_even_at_different_paths(self):
        first = period()
        second = period(START + 20 * DAY, 2)
        path = path_for(second, 42)
        with self.assertRaisesRegex(ValueError, "Already submitted"):
            check_addition(path, encode(second), 42, index(first))
        adjacent = period(START + 21 * DAY, 2)
        check_addition(path_for(adjacent, 42), encode(adjacent), 42, index(first))
        with TemporaryDirectory() as tmp:
            for doc in (first, second):
                file = Path(tmp) / path_for(doc, 42)
                file.parent.mkdir(parents=True)
                file.write_bytes(encode(doc))
            with self.assertRaisesRegex(ValueError, "Duplicate participant"):
                history(Path(tmp))

    def test_stale_history_stops_publication_before_a_write(self):
        def request(path, data=None):
            self.assertIsNone(data)
            if path == "user":
                return {"login": "visitor", "id": 42}
            if path.endswith("/heads/main"):
                return {"object": {"sha": "abc"}}
            return {"truncated": False, "tree": [{"path": path_for(period(START - DAY), 42)}]}

        with self.assertRaisesRegex(ValueError, "Refresh"):
            publish(encode(period()), {}, "visitor", request)

    def test_private_overlay_keeps_new_dates_and_prefers_accepted_days(self):
        with TemporaryDirectory() as folder, patch.object(observatory, "ROOT", Path(folder)):
            accepted = period(length=7, rates=[2000] * 7)
            path = Path(folder) / path_for(accepted, 42)
            path.parent.mkdir(parents=True)
            path.write_bytes(encode(accepted))
            (Path(folder) / "week-private.json").write_bytes(encode(period()))
            args = observatory.parser().parse_args(
                ["community", "--personal", folder, "--github-id", "42", "--json"]
            )
            with redirect_stdout(StringIO()) as output:
                observatory.community(args)
            rows = json.loads(output.getvalue())["weekly"]
            self.assertEqual(len(rows), 15)
            self.assertEqual(rows[0]["mean"], 2000)
            self.assertEqual(rows[-1]["mean"], 1017)


class RollingRates(TestCase):
    def test_split_files_equal_one_capture_and_missing_day_breaks_windows(self):
        full = summary(index(period()), 100)
        split = summary(index(period(length=17), period(START + 17 * DAY, 4, range(1017, 1021))), 100)
        self.assertEqual(split, full)
        rows = full["weekly"]
        self.assertEqual(len(rows), 15)
        self.assertEqual([r["paired"] for r in rows], [0] * 7 + [1] * 8)
        self.assertEqual((rows[0]["mean"], rows[0]["daily_mean"]), (1003, 1006))
        self.assertAlmostEqual(rows[7]["change"], 700 / 1003)
        doc = period()
        doc["days"].remove(10)
        doc["spans"].pop(10)
        missing = summary(index(validate(encode(doc))), 100)
        self.assertEqual(len(missing["weekly"]), 8)
        self.assertTrue(all(r["paired"] == 0 for r in missing["weekly"]))
        files = artifacts(full)
        self.assertIn("7 days ending", files["community-light.svg"])
        self.assertIn("Daily history", files["README.md"])
        self.assertIn("2025-12-09", files["README.md"])
        self.assertEqual(files["community-light.svg"].count("<circle "), 9)

    def test_nonoverlapping_confirmation_looks_back_seven_dots(self):
        docs = {}
        for i in range(10):
            doc = period(rates=[1000 + i] * 7 + [700 + i] * 14)
            docs[key_for(doc, i)] = doc
        rows = summary(docs, 200)["weekly"]
        self.assertTrue(rows[7]["flag"])
        self.assertFalse(rows[-2]["flag"])
        self.assertTrue(rows[-1]["follow_up"]["confirmed"])
        self.assertEqual(rows[-1]["follow_up"]["week"], str(START))

    def test_coverage_uses_points_and_active_days_inside_each_window(self):
        doc = period(length=8)
        doc["spans"] = [doc["spans"][0], doc["spans"][6], doc["spans"][7]]
        doc["spans"][2]["end"] = 9
        data = summary(index(validate(encode(doc))), 100)
        self.assertEqual([r["week"] for r in data["weekly"]], [str(START)])
        self.assertEqual(data["thin"], 1)


class ReviewRegressions(TestCase):
    def test_two_different_model_selections_cannot_fill_one_anothers_dates(self):
        docs = {}
        for who in range(10):
            a = period(length=4)
            b = period(START + 4 * DAY, 3)
            for row in b["spans"]:
                row["activity"][0]["model"] = "gpt-6.2-sol"
            for doc in (a, b):
                docs[key_for(doc, who)] = validate(encode(doc))
        result = summary(docs, 200)
        self.assertEqual(result["weekly"], [])
        self.assertEqual(result["comparisons"], [])
        self.assertEqual(result["thin"], 20)

    def test_copied_window_blocked_under_different_account_even_split_over_two_files(self):
        existing = index(period())
        copy = period(length=7)
        with self.assertRaisesRegex(ValueError, "Duplicate seven-day"):
            check_addition(path_for(copy, 43), encode(copy), 43, existing)
        head = period(length=4)
        tail = period(START + 4 * DAY, 3, range(1004, 1007))
        for r in tail["spans"]:
            r["start"] += 40
            r["end"] += 40
        existing[key_for(head, participant(43))] = head
        with self.assertRaisesRegex(ValueError, "Duplicate seven-day"):
            check_addition(path_for(tail, 43), encode(tail), 43, existing)
        tail["spans"][0]["activity"][0]["uncached"] += 1
        check_addition(path_for(tail, 43), encode(tail), 43, existing)

    def test_redated_excerpt_rejected_but_same_observations_in_adjacent_windows_are_valid(self):
        copy = period(START + 21 * DAY, 7)
        with self.assertRaisesRegex(ValueError, "Duplicate seven-day"):
            check_addition(path_for(copy, 42), encode(copy), 42, index(period()))
        sparse = period(length=8)
        sparse["spans"] = sparse["spans"][1:3]
        check_addition(path_for(sparse, 42), encode(sparse), 42, {})
        rows = summary(index(sparse), 100)["weekly"]
        self.assertEqual([row["mean"] for row in rows], [1001.5, 1001.5])

    def test_quiet_private_day_completes_six_accepted_days(self):
        with TemporaryDirectory() as folder, patch.object(observatory, "ROOT", Path(folder)):
            accepted = period(length=6)
            path = Path(folder) / path_for(accepted, 42)
            path.parent.mkdir(parents=True)
            path.write_bytes(encode(accepted))
            private = dict(accepted, days=list(range(7)))
            (Path(folder) / "week-local.json").write_bytes(encode(private))
            args = observatory.parser().parse_args(
                ["community", "--personal", folder, "--github-id", "42", "--json"]
            )
            with redirect_stdout(StringIO()) as output:
                observatory.community(args)
            row, = json.loads(output.getvalue())["weekly"]
            self.assertEqual((row["mean"], row["daily_n"]), (1002.5, 0))

    def test_pending_overlap_is_checked_before_upload_even_on_second_page(self):
        import base64
        from usage.publish import check_pending

        pending = period(START - 5 * DAY, 7)
        raw = encode(pending)

        def request(path, data=None):
            self.assertIsNone(data)
            if path == "user":
                return {"login": "visitor", "id": 42}
            if path.endswith("/heads/main"):
                return {"object": {"sha": "abc"}}
            if "/git/trees/" in path:
                return {"truncated": False, "tree": []}
            if path.endswith("&page=1"):
                return [{"user": {"id": 99}}] * 100
            if path.endswith("&page=2"):
                return [{"user": {"id": 42}, "number": 123}]
            if "/pulls/123/files" in path:
                return [{"filename": path_for(pending, 42), "sha": "file"}]
            self.assertTrue(path.endswith("/git/blobs/file"))
            return {"content": base64.b64encode(raw).decode(), "size": len(raw)}

        with self.assertRaisesRegex(ValueError, "overlap open PR"):
            publish(encode(period()), {}, "visitor", request)
        check_pending(request, 42, period(START + 2 * DAY))

    def test_offline_preparation_omits_dates_in_the_middle_and_preserves_offsets(self):
        from test_measurement import jsonl

        with TemporaryDirectory() as folder, patch.object(observatory, "ROOT", Path(folder) / "repo"):
            root = Path(folder)
            (root / "sessions").mkdir()
            (root / "sessions/test.jsonl").write_text(jsonl())
            accepted = period(date(2025, 10, 1), 3)
            path = observatory.ROOT / path_for(accepted, 42)
            path.parent.mkdir(parents=True)
            path.write_bytes(encode(accepted))
            args = observatory.parser().parse_args([
                "prepare", "--github-id", "42", "--end", "2025-10-15", "--model", "all",
                "--home", folder, "--out", str(root / "out"),
            ])
            with patch("subprocess.run") as run, patch("socket.socket") as socket, redirect_stdout(StringIO()):
                observatory.local(args)
                run.assert_not_called()
                socket.assert_not_called()
            candidate = next((root / "out").glob("candidate-*.json"))
            doc = validate(candidate.read_bytes())
            self.assertEqual(doc["start"], "2025-09-24")
            self.assertEqual(doc["days"], [*range(7), *range(10, 21)])
            self.assertEqual(doc["spans"][0]["day"], 12)
            self.assertNotIn("PRIVATE", candidate.read_text())
