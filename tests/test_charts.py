"""Exercise the published view from synthetic accounts and a throwaway Git repository."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.etree import ElementTree as ET

from test_comparisons import ALL, ASTRA, SOL, W1, W2, W3, W4, week
from test_submissions import legacy

from usage.charts import model_name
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


class Charts(TestCase):
    def test_missing_weeks_break_lines_and_the_period_mean_weights_weeks_equally(self):
        docs = {}
        for week_id, count, value in [
            (W1, 30, 100_000_000),
            (W2, 9, 150_000_000),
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
            self.assertIn("10 people", labels)
            self.assertEqual(len(list(fig.iter(SVG + "circle"))), 3)
            # One sloped segment from W3 to W4. Never join across W2.
            lines = [
                r
                for r in fig.iter(SVG + "line")
                if r.get("x1") != r.get("x2") and r.get("y1") != r.get("y2")
            ]
            self.assertEqual(len(lines), 1)

    def test_empty_or_thin_data_never_draws_an_estimate(self):
        for docs in ({}, cohort(W1, 9, {ASTRA: 300000000})):
            files = artifacts(summary(docs, 100))
            self.assertIn("10 people", files["README.md"])
            for k, content in files.items():
                if k.endswith(".svg"):
                    self.assertFalse(list(ET.fromstring(content).iter(SVG + "circle")))
                    self.assertNotIn("Astra", content)
        with self.assertRaisesRegex(ValueError, "Private"):
            artifacts(dict(summary({}), private=True))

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
        self.assertIn("No estimate", other)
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
            public_charts(root, check=True)
            content = "".join(f.read_text() for f in gallery.iterdir())
            self.assertIn("Sol 6.2", content)
            self.assertNotIn("Astra", content)
            self.assertNotIn(participant(1), content)
            self.assertNotIn("spans", content)
            path.write_bytes(encode(week({SOL: 500000}, W2)))
            with self.assertRaisesRegex(ValueError, "clean, committed"):
                public_charts(root)
            git("restore", "submissions")
            symlink = gallery / "community-dark.svg"
            symlink.unlink()
            symlink.symlink_to(path)
            with self.assertRaisesRegex(ValueError, "symlink"):
                public_charts(root)
