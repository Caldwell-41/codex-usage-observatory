"""Exercise the published view from synthetic accounts and a throwaway Git repository."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree as ET

from test_comparisons import ALL, ASTRA, SOL, W1, W2, W3, W4, week
from test_submissions import legacy

from usage import REPORT_FOOTER
from usage.charts import model_name, percent
from usage.community import summary
from usage.data import encode, participant, path_for
from usage.gallery import artifacts, public_charts
from usage.models import MODELS

SVG = "{http://www.w3.org/2000/svg}"


def cohort(day, people, amounts, **options):
    return {
        (day, i, ALL): week({m: v + i for m, v in amounts.items()}, day, **options)
        for i in range(people)
    }


def interval_bars(fig):
    """Count vertical bars at observed dates, ignoring rules and warning decorations."""
    positions = {dot.get("cx") for dot in fig.iter(SVG + "circle")}
    return sum(
        line.get("x1") == line.get("x2") and line.get("x1") in positions
        for line in fig.iter(SVG + "line")
    )


class Charts(TestCase):
    def test_missing_weeks_break_lines_and_the_period_mean_weights_weeks_equally(self):
        docs = {}
        for week_id, count, value in [
            (W1, 30, 100_000_000),
            (W3, 20, 200_000_000),
            (W4, 10, 300_000_000),
        ]:
            docs.update(cohort(week_id, count, {ASTRA: value}))
        files = artifacts(summary(docs, 200))
        for name, content in files.items():
            if not name.endswith(".svg"):
                continue
            fig = ET.fromstring(content)
            labels = [x.text for x in fig.iter(SVG + "text")]
            self.assertIn("3-week mean", labels)
            self.assertEqual(labels[labels.index("3-week mean") + 1], "20M")
            self.assertIn("30M", labels)
            self.assertIn("10 accounts", labels)
            self.assertEqual(len(list(fig.iter(SVG + "circle"))), 3)
            # One sloped segment from W3 to W4. Never join across W2.
            lines = [
                r
                for r in fig.iter(SVG + "line")
                if r.get("x1") != r.get("x2") and r.get("y1") != r.get("y2")
            ]
            self.assertEqual(len(lines), 1)

    def test_example_only_when_no_account_qualifies_and_never_in_the_analysis(self):
        ineligible = cohort(W1, 1, {SOL: 300000})
        ineligible[W1, 0, ALL]["spans"][1]["end"] = 9  # 19 points over two days
        for docs in ({}, ineligible):
            data = summary(docs, 100)
            files = artifacts(data)
            self.assertFalse(data["weekly"])
            self.assertFalse(data["comparisons"])
            self.assertIn("No eligible community", files["README.md"])
            self.assertTrue(files["README.md"].endswith(REPORT_FOOTER))
            for k, content in files.items():
                if k.endswith(".svg"):
                    fig = ET.fromstring(content)
                    self.assertEqual(len(list(fig.iter(SVG + "circle"))), 3)
                    labels = [el.text for el in fig.iter(SVG + "text")]
                    for label in ("1.40M", "1.36M", "1.39M"):
                        self.assertIn(label, labels)
                    self.assertIn("Mean tokens per 1%", labels)
                    self.assertIn("1.38 million", labels)
                    self.assertIn("Preliminary example · 1 account", content)
                    self.assertNotIn("Week starting", content)
                    self.assertNotIn("Sol", content)
        with self.assertRaisesRegex(ValueError, "Private"):
            artifacts(summary({}, private=True))

    def test_example_dates_align_with_the_dots_and_resets_divide_the_periods(self):
        files = artifacts(summary({}))
        for name, content in files.items():
            if not name.endswith(".svg"):
                continue
            fig = ET.fromstring(content)
            labels = {el.text: float(el.get("x")) for el in fig.iter(SVG + "text")}
            dates = [labels[d] for d in ("13–14 Dec", "14–18 Dec", "18 Dec")]
            self.assertEqual(dates, [float(dot.get("cx")) for dot in fig.iter(SVG + "circle")])
            vertical = {
                float(line.get("x1"))
                for line in fig.iter(SVG + "line")
                if line.get("x1") == line.get("x2")
            }
            for i in (1, 2):
                x = labels[f"Reset {i}"]
                self.assertIn(x, vertical)
                self.assertLess(dates[i - 1], x)
                self.assertLess(x, dates[i])

    def test_real_rates_replace_the_example_before_intervals_or_signals_are_available(self):
        for count in (1, 9, 10):
            docs = cohort(W1, count, {SOL: 20_000_000})
            docs.update(cohort(W2, count, {SOL: 10_000_000}))
            data = summary(docs, 200)
            files = artifacts(data)
            page = files["README.md"]
            self.assertNotIn("Astra", page)
            self.assertTrue(page.endswith(REPORT_FOOTER))
            self.assertIn("1,000,000", page)
            self.assertEqual("Signal" in page, count == 10)
            for name, content in files.items():
                if not name.endswith(".svg"):
                    continue
                fig = ET.fromstring(content)
                dots = list(fig.iter(SVG + "circle"))
                self.assertEqual(len(dots), 2)
                self.assertEqual(interval_bars(fig), 2 if count == 10 else 0)
                self.assertEqual("Preliminary" in content, count < 10)
                self.assertIn(f"{count} account" + ("s" if count != 1 else ""), content)
                self.assertNotIn("1.38M", content)
                self.assertNotIn("1.38 million", content)

    def test_weekly_intervals_do_not_imply_enough_matches_for_a_change_test(self):
        docs = cohort(W1, 10, {ASTRA: 20_000_000})
        docs.update(cohort(W2, 10, {ASTRA: 10_000_000}))
        docs[W2, 10, ALL] = docs.pop((W2, 0, ALL))  # Nine accounts returned.
        files = artifacts(summary(docs, 200))
        self.assertEqual(interval_bars(ET.fromstring(files["community-light.svg"])), 2)
        self.assertNotIn("Median change", files["README.md"])
        self.assertNotIn("Signal", files["README.md"])

    def test_preliminary_counts_belong_to_dots_and_only_warn_on_the_affected_chart(self):
        docs = cohort(W1, 10, {SOL: 20_000_000}, plan="plus")
        for date, n in ((W2, 1), (W3, 9), (W4, 10)):
            docs.update(cohort(date, n, {ASTRA: 10_000_000}))
        files = artifacts(summary(docs, 200))
        title = "Preliminary results · 1–9 accounts per hollow dot"
        self.assertIn(title, files["README.md"])
        self.assertNotIn("Preliminary", files["community-plus-weekly-light.svg"])
        fig = ET.fromstring(files["community-light.svg"])
        labels = [el.text for el in fig.iter(SVG + "text")]
        self.assertIn(title, labels)
        index = labels.index("Accounts") + 1
        self.assertEqual(labels[index : index + 3], ["1", "9", "10"])
        background = fig.find(SVG + "rect").get("fill")
        hollow = [dot.get("fill") == background for dot in fig.iter(SVG + "circle")]
        self.assertEqual(hollow, [True, True, False])

    def test_each_headline_dates_its_latest_qualifying_mean_and_median(self):
        docs = cohort(W1, 10, {ASTRA: 20_000_000, SOL: 40_000_000})
        docs.update(cohort(W2, 10, {SOL: 50_000_000}))
        docs[W1, 10, ALL] = week({ASTRA: 130_000_000})
        docs.update(cohort(W3, 1, {ASTRA: 999_000_000}))
        files = artifacts(summary(docs, 500))
        page = files["README.md"]
        self.assertIn("Median weighted tokens per 1%", page)
        self.assertIn("3,000,000 (", page)
        self.assertIn("2,000,000 (", page)
        self.assertIn("21 Dec 2025", page)
        for name, content in files.items():
            if not name.endswith(".svg"):
                continue
            fig = ET.fromstring(content)
            labels = [node.text for node in fig.iter(SVG + "text")]
            astra = labels[labels.index("Astra 6.3") : labels.index("Sol 6.2")]
            self.assertIn("3M", astra)
            self.assertIn("Median 2M", astra)
            self.assertIn("1 Dec 2025", astra)
            self.assertIn("8 Dec 2025", labels[labels.index("Sol 6.2") :])
            # The latest one-account week is plotted without replacing the dated headline.
            self.assertIn("Preliminary", content)
            self.assertIn("1 account", content)
            self.assertEqual(len(list(fig.iter(SVG + "circle"))), 4)
            self.assertIn("99,900,000", page)
            self.assertEqual(interval_bars(fig), 3)

    def test_gallery_reports_a_two_week_change_without_a_prior_weekly_signal(self):
        docs = {}
        for day, amount in ((W1, 100000), (W2, 91000), (W3, 82810)):
            docs.update(cohort(day, 10, {ASTRA: amount}))
        page = artifacts(summary(docs, 500))["README.md"]
        self.assertIn("Two-week signal", page)
        self.assertIn("-17.2%", page)
        self.assertNotIn("Repeated", page)

    def test_extreme_differences_are_readable_in_the_pair_chart(self):
        self.assertEqual(percent(200000), "+200k%")
        docs = cohort(W1, 12, {ASTRA: 100000, SOL: 800_400_000})
        fig = ET.fromstring(artifacts(summary(docs, 300))["community-narrow-light.svg"])
        labels = [el.text for el in fig.iter(SVG + "text")]
        self.assertIn("Equal", labels)
        self.assertIn("+200k%", labels)

    def test_all_eight_models_render_and_each_pair_has_a_table_row(self):
        amounts = {m: (index + 1) * 1_000_000 for index, m in enumerate(MODELS)}
        docs = cohort(W1, 10, amounts)
        files = artifacts(summary(docs, 200))
        page = files["README.md"]
        for m in MODELS:
            self.assertIn(model_name(m), page)
        for name, content in files.items():
            if name.endswith(".svg"):
                fig = ET.fromstring(content)
                self.assertIsNotNone(fig.find(SVG + "desc"))
                self.assertEqual(len(list(fig.iter(SVG + "circle"))), len(MODELS) * 2 - 1)
                self.assertIn(name, page)
        self.assertEqual(
            len([s for s in page.splitlines() if s.startswith("| ") and "% to " in s]), 28
        )

    def test_separate_plan_meter_latest_week_and_unpriced_sample(self):
        docs = cohort(W1, 11, {ASTRA: 300000})
        # Ten people on both, but just nine with complete request sizes.
        latest = cohort(W2, 10, {ASTRA: 300000, SOL: 400000}, plan="plus", meter="five_hour")
        latest[W2, 3, ALL]["spans"][1]["activity"][0]["context"] = "unknown"
        files = artifacts(summary({**docs, **latest}, 200))
        main = files["community-light.svg"]
        self.assertIn("Plus · five-hour limit", main)
        self.assertIn("14 Dec 2025 GMT", main)
        self.assertNotIn("Pro Lite", main)
        self.assertNotIn("Equal", main)
        self.assertIn("| 9 | — |", files["README.md"])
        other = files["community-prolite-weekly-light.svg"]
        self.assertIn("1 Dec 2025", other)
        self.assertIn("11 accounts", other)
        self.assertNotIn("Sol", other)

    def test_public_generation_uses_only_clean_committed_cc0_history_and_checks_staleness(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root)

            git("init", "-q")
            git("config", "user.name", "Synthetic")
            git("config", "user.email", "example@example.invalid")
            git("config", "commit.gpgsign", "false")
            git("commit", "-qm", "base", "--allow-empty")
            public_charts(root)
            gallery = root / "media"
            status = (gallery / "community-light.svg").read_bytes()
            for i in range(1, 11):
                for doc in (legacy(1, amount=500000 + i), week({SOL: 100000 + i}, W2)):
                    path = root / path_for(doc, i)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(encode(doc))
            with self.assertRaisesRegex(ValueError, "clean, committed"):
                public_charts(root)
            self.assertEqual((gallery / "community-light.svg").read_bytes(), status)
            git("add", "submissions")
            git("commit", "-qm", "synthetic public data")
            with self.assertRaisesRegex(ValueError, "out of date"):
                public_charts(root, check=True)
            self.assertEqual((gallery / "community-light.svg").read_bytes(), status)
            public_charts(root)
            # A new calculation alone can make the saved chart stale.
            with patch("usage.models.Weights.tokens", return_value=26_000_000):
                with self.assertRaisesRegex(ValueError, "out of date"):
                    public_charts(root, check=True)
            public_charts(root, check=True)
            content = "".join(f.read_text() for f in gallery.iterdir())
            self.assertIn("Sol 6.2", content)
            self.assertNotIn("Astra", content)
            self.assertNotIn(participant(1), content)
            self.assertNotIn("spans", content)
            # Run the CLI against this repository, using the real modules as its library.
            source = Path(__file__).resolve().parents[1]
            (root / "observatory.py").write_bytes((source / "observatory.py").read_bytes())
            env = {**os.environ, "PYTHONPATH": str(source)}
            cli = [sys.executable, "observatory.py", "charts", "--check"]
            subprocess.run(cli, cwd=root, env=env, check=True, capture_output=True)
            edited = gallery / "community-light.svg"
            original = edited.read_bytes()
            edited.write_bytes(original + b"<!-- stale -->")
            result = subprocess.run(cli, cwd=root, env=env, capture_output=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"out of date", result.stderr)
            self.assertEqual(edited.read_bytes(), original + b"<!-- stale -->")
            edited.write_bytes(original)
            git("update-index", "--skip-worktree", str(path))
            path.write_bytes(encode(week({SOL: 500000}, W2)))
            self.assertFalse(git("diff", "--name-only", "HEAD", "--", "submissions"))
            with self.assertRaisesRegex(ValueError, "clean, committed"):
                public_charts(root)
            git("update-index", "--no-skip-worktree", str(path))
            with self.assertRaisesRegex(ValueError, "clean, committed"):
                public_charts(root)
            git("restore", "submissions")
            symlink = gallery / "community-dark.svg"
            symlink.unlink()
            symlink.symlink_to(path)
            with self.assertRaisesRegex(ValueError, "symlink"):
                public_charts(root)
