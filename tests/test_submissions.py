import base64
import subprocess
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from usage.collect import Event, timestamp
from usage.community import adjust, analyse, report
from usage.data import (
    MAX_BYTES,
    check_addition,
    encode,
    packet,
    participant,
    public_path,
    review,
    validate,
)
from usage.gate import verify
from usage.meter import Bucket
from usage.models import V1_MODEL
from usage.publish import UPSTREAM, pr_title, publish, submit

W1 = "2025-12-01"
W2 = "2025-12-08"


def sample(week=W1, amount=100000, model=V1_MODEL):
    t = timestamp(week)
    rows = []
    for day in (0, 1):
        row = Bucket("plus", "weekly", 42, t + day * 86400, 10 * day, 10 * day + 10)
        row.record(
            Event(row.time, "a" * 64, row.plan, "target", 2, amount, 0, 0, (), model, "standard")
        )
        rows.append(row)
    return packet(rows, date.fromisoformat(week))


def legacy(version, model=V1_MODEL, amount=100000):
    spans = [
        dict(
            day=d,
            plan="plus",
            meter="weekly",
            window=1,
            start=10 * d,
            end=10 * d + 10,
            calls=2,
            uncached=amount,
            cached=0,
            output=0,
        )
        for d in (0, 1)
    ]
    return dict(schema=version, model=model, speed="standard", week=W1, spans=spans)


class Submissions(TestCase):
    def test_minimal_payload_and_owner_namespace(self):
        doc = sample()
        raw = encode(doc)
        path = public_path(W1, 32)
        self.assertEqual(check_addition(path, raw, 32, {}), doc)
        self.assertNotIn(b"2025-12-02", raw)
        self.assertNotIn(b"42", raw)
        with self.assertRaises(ValueError):
            check_addition(path, raw, 33, {})
        with self.assertRaises(ValueError):
            check_addition(path, raw, 32, {(W1, participant(32), V1_MODEL): sample(amount=99)})
        with self.assertRaises(ValueError):
            check_addition(path, raw, 32, {(W2, participant(91), V1_MODEL): sample(W2)})

    def test_reject_extra_fields_gaps_and_wrong_types(self):
        doc = sample()
        for key, value in [
            ("prompt", "private"),
            ("calls", True),
            ("uncached", 1.5),
            ("start", 9),
            ("day", 7),
            ("end", 101),
            ("output", -1),
            ("window", 3),
            ("plan", {}),
            ("meter", "other"),
            ("calls", 0),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                bad = deepcopy(doc)
                row = bad["spans"][1]
                if key in ("calls", "uncached", "output"):
                    row["activity"][0][key] = value
                else:
                    row[key] = value
                validate(encode(bad))
        for bad in [
            dict(doc, note="private"),
            dict(doc, schema=True),
            dict(doc, start="2025-12-02", days=[1, 2]),
            dict(doc, start="2999-12-01"),
            dict(doc, speed="fast"),
            dict(doc, license="other"),
        ]:
            with self.assertRaises(ValueError):
                validate(encode(bad))
        with self.assertRaises(ValueError):
            validate(encode(doc).replace(b'"schema": 4', b'"schema": 4, "schema": 4'))

    def test_local_preview_does_not_make_requests(self):
        with (
            TemporaryDirectory() as tmp,
            patch("usage.publish.subprocess.run") as run,
            redirect_stdout(StringIO()),
        ):
            file = Path(tmp) / "my-week.json"
            file.write_bytes(encode(sample()))
            checksum = sha256(file.read_bytes()).hexdigest()
            submit(file, {}, False, False)
            with self.assertRaisesRegex(ValueError, "confirm-coverage"):
                submit(file, {}, True, False, "tester", True, checksum)
            with self.assertRaisesRegex(ValueError, "accept-cc0"):
                submit(file, {}, True, True, "tester", False, checksum)
            with self.assertRaisesRegex(ValueError, "account"):
                submit(file, {}, True, True, None, True, checksum)
            run.assert_not_called()

    def test_preview_checksum_refuses_changed_file_before_network(self):
        with (
            TemporaryDirectory() as tmp,
            redirect_stdout(StringIO()) as output,
            patch("usage.publish.publish") as publish_file,
        ):
            path = Path(tmp) / "candidate.json"
            raw = encode(sample())
            path.write_bytes(raw)
            submit(path, {}, False, False)
            checksum = output.getvalue().split("Preview SHA-256: ")[1].splitlines()[0]
            self.assertEqual(len(checksum), 64)
            with self.assertRaisesRegex(ValueError, "--sha256"):
                submit(path, {}, True, True, "visitor", True)
            path.write_bytes(encode(sample(amount=300000)))
            with self.assertRaisesRegex(ValueError, "differs from the reviewed"):
                submit(path, {}, True, True, "visitor", True, checksum)
            publish_file.assert_not_called()
            path.write_bytes(raw)
            submit(path, {}, True, True, "visitor", True, checksum)
            publish_file.assert_called_once_with(raw, {}, "visitor")

    def test_large_jump_requests_review_and_oversize_file_offers_recovery(self):
        doc = sample()
        doc["spans"] = doc["spans"][:1]
        doc["spans"][0]["end"] = 25
        doc["spans"][0]["activity"][0].update(calls=1, context="short", uncached=100)
        self.assertIn("10 points per call", review(validate(encode(doc)), {}))
        with self.assertRaisesRegex(ValueError, "one model"):
            validate(b" " * (MAX_BYTES + 1))

    def test_account_mismatch_stops_before_any_write(self):
        calls = []

        def fake(path, data=None):
            calls.append((path, data))
            return {"login": "work", "id": 2}

        with self.assertRaisesRegex(ValueError, "differs"):
            publish(encode(sample()), {}, "personal", fake)
        self.assertEqual(calls, [("user", None)])

    def test_pr_title_uses_first_and_last_covered_dates(self):
        for start, days, expected in (
            ("2026-11-28", list(range(21)), "from 28 Nov to 18 Dec 2026"),
            ("2025-12-30", [0, 1, 5], "from 30 Dec 2025 to 4 Jan 2026"),
            ("2026-01-04", [0], "on 4 Jan 2026"),
        ):
            with self.subTest(start=start):
                doc = dict(schema=4, start=start, days=days)
                self.assertEqual(pr_title("Caldwell-41", doc), f"Caldwell-41: Codex usage {expected}")

    def test_publish_uses_one_file_on_a_fork_and_no_local_git_changes(self):
        calls = []

        def fake(path, data=None, missing=False):
            calls.append((path, data))
            if path == "user":
                return {"login": "tester", "id": 44}
            if "/pulls?" in path:
                return []
            if "/git/trees/" in path:
                return {"truncated": False, "tree": []}
            if path == "repos/tester/codex-usage-observatory":
                if not any(endpoint.endswith("/forks") for endpoint, _ in calls):
                    return None
                return {"parent": {"full_name": UPSTREAM}}
            if path.endswith("/main"):
                return {"object": {"sha": "b" * 40}}
            if path.endswith("/pulls"):
                return {"html_url": "https://example.org/pr"}
            return {}

        raw = encode(sample())
        with redirect_stdout(StringIO()):
            self.assertEqual(publish(raw, {}, "TeStEr", fake), "https://example.org/pr")
        uploads = [(p, d) for p, d in calls if d and "content" in d]
        self.assertEqual(len(uploads), 1)
        path, content = uploads[0]
        self.assertEqual(
            path, "repos/tester/codex-usage-observatory/contents/" + public_path(W1, 44)
        )
        self.assertEqual(base64.b64decode(content["content"]), raw)
        self.assertEqual(calls[-1][1]["title"], "tester: Codex usage from 1 Dec to 7 Dec 2025")
        self.assertEqual(calls[-1][1]["head"], "tester:" + content["branch"])
        self.assertEqual(calls[-1][1]["base"], "main")
        self.assertIn("CC0 1.0", calls[-1][1]["body"])
        self.assertEqual(content["author"]["email"], "44+tester@users.noreply.github.com")

    def test_actual_git_diff_gate_rejects_mixed_pr_and_unauthorised_paths(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            root = Path(tmp)

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root)

            git("init", "-q")
            git("config", "user.email", "test@example.invalid")
            git("config", "user.name", "Synthetic")
            git("config", "commit.gpgsign", "false")
            git("commit", "-q", "--allow-empty", "-m", "base")
            base = git("rev-parse", "HEAD").strip().decode()
            # A second temporary directory represents CI's trusted base checkout.
            trusted = root / "trusted"
            trusted.mkdir()
            path = root / public_path(W1, 32)
            path.parent.mkdir(parents=True)
            path.write_bytes(encode(sample()))
            git("add", "submissions")
            git("commit", "-qm", "measurements")
            self.assertEqual(verify(base, "HEAD", 32, trusted, git), "data")
            with self.assertRaises(ValueError):
                verify(base, "HEAD", 33, trusted, git)
            (root / "script.py").write_text("raise RuntimeError()")
            git("add", "script.py")
            git("commit", "-qm", "mixed")
            with self.assertRaises(ValueError):
                verify(base, "HEAD", 32, trusted, git)


class Community(TestCase):
    def test_paired_signal_and_single_heavy_user(self):
        docs = {}
        for person in range(11):
            docs[W1, person, V1_MODEL] = sample(W1, 100000 + person)
            docs[W2, person, V1_MODEL] = sample(W2, 80000 + person if person else 15000000)
        docs[W2, 99, V1_MODEL] = sample(W2, 5000000)
        rows, thin = analyse(docs, 500)
        self.assertEqual(thin, 0)
        last = rows[-1]
        self.assertEqual((last["paired"], last["n"]), (11, 12))
        self.assertAlmostEqual(last["change"], -20, places=2)
        self.assertTrue(last["flag"])
        self.assertIn("Signal", report(docs))

    def test_thin_and_small_effect_are_exploratory(self):
        docs = {}
        for person in range(10):
            docs[W1, person, V1_MODEL] = sample(W1, 100000 + person)
            docs[W2, person, V1_MODEL] = sample(W2, 98000 + person)
        rows, _ = analyse(docs, 500)
        self.assertFalse(rows[-1]["flag"])
        docs[W1, 0, V1_MODEL]["spans"].pop()
        rows, thin = analyse(docs, 500)
        # The first and next rolling window now each have only one active day.
        self.assertEqual(thin, 2)
        self.assertEqual(rows[-1]["paired"], 9)
        self.assertNotIn("ci", rows[-1])

    def test_legacy_to_v3_collector_switch_cannot_trigger_a_signal(self):
        docs = {}
        for i in range(12):
            docs[W1, i, V1_MODEL] = legacy(2, amount=100000 + i)
            docs[W2, i, V1_MODEL] = sample(W2, 50000 + i)
        rows, _ = analyse(docs, 100)
        self.assertEqual(rows[-1]["n"], 12)
        self.assertEqual(rows[-1]["paired"], 0)
        self.assertFalse(rows[-1]["flag"])
        self.assertIn("Excluded 12 comparisons", report(docs))

    def test_multiplicity_and_interval_crossing(self):
        tests = [
            dict(p=0.02, change=12, ci=(4, 22)),
            dict(p=0.03, change=14, ci=(6, 16)),
            dict(p=0.04, change=15, ci=(11, 19)),
        ]
        adjust(tests)
        self.assertTrue(all(not r["flag"] for r in tests))
        t = dict(p=0.001, change=-11, ci=(-15, 1))
        adjust([t])
        self.assertFalse(t["flag"])
