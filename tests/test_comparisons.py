"""Synthetic account-weeks. No user sessions or GitHub calls."""

import json
from contextlib import redirect_stdout
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from random import Random
from statistics import fmean, median
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from test_submissions import W1, W2, legacy

import observatory
from usage import REPORT_FOOTER
from usage.community import mean_interval, median_interval, report, summary
from usage.data import encode, participant, series, validate
from usage.models import ALL, MODELS, SHORT_LIMIT, V1_MODEL
from usage.pricing import PRICE_CARDS, REFERENCE, api_per_point
from usage.stats import interval

ASTRA = V1_MODEL
SOL = "gpt-6.2-sol"
W3 = "2025-12-15"
W4 = "2025-12-22"


def week(values, day=W1, plan="prolite", meter="weekly"):
    """Ten points per model on each of two days, with a reset between days."""
    spans = []
    for d in (0, 1):
        for i, (model, amount) in enumerate(values.items()):
            activity = dict(
                model=model,
                context="short",
                speed="standard",
                calls=1 + (amount - 1) // SHORT_LIMIT,
                uncached=amount,
                cached=0,
                output=0,
                writes=0,
            )
            spans.append(
                dict(
                    plan=plan,
                    meter=meter,
                    window=d + 1,
                    day=d,
                    start=10 * i,
                    end=10 * i + 10,
                    status="isolated",
                    activity=[activity],
                )
            )
    return validate(encode(dict(schema=3, license="CC0-1.0", week=day, spans=spans)))


class Pricing(TestCase):
    def test_price_each_request_band_with_cached_input_and_output(self):
        doc = week({ASTRA: 2000})
        a, b = (r["activity"][0] for r in doc["spans"])
        a.update(cached=270000, output=500)
        b.update(context="long", cached=270001, output=500)
        _, row = next(series(validate(encode(doc))))
        short = 8 * 2000 + 0.4 * 270000 + 40 * 500
        long = 16 * 2000 + 0.8 * 270001 + 60 * 500
        self.assertAlmostEqual(row["api"], (short + long) / 20_000_000)
        self.assertAlmostEqual(row["flat_api"], (short * 2 + 0.4) / 20_000_000)
        self.assertEqual(row["rate"], (4000 + 0.05 * 540001 + 5 * 1000) / 20)
        self.assertEqual(row["raw"], 545001 / 20)
        self.assertEqual(set(PRICE_CARDS[REFERENCE]), set(MODELS))

    def test_unknown_context_or_missing_card_does_not_drop_tokens_or_impute_price(self):
        doc = week({SOL: 400000})
        doc["spans"][1]["activity"][0]["context"] = "unknown"
        _, item = next(series(validate(encode(doc))))
        self.assertEqual(item["rate"], 40000)
        self.assertIsNone(item["api"])
        self.assertIsNone(item["flat_api"])
        self.assertIsNone(next(series(legacy(1)))[1]["api"])
        self.assertEqual(api_per_point("unlisted-model", [], 2), (None, None))

    def test_short_control_explains_a_long_request_price_difference(self):
        docs = {}
        for i in range(10):
            amount = 100000 + i
            doc = week({ASTRA: amount, SOL: 4 * amount})
            for r in doc["spans"]:
                a = r["activity"][0]
                if a["model"] == SOL:
                    a.update(context="long", calls=1)
            docs[W1, i, ALL] = validate(encode(doc))
        (comparison,) = summary(docs, 500)["comparisons"]
        self.assertEqual((comparison["reference"], comparison["model"]), (ASTRA, SOL))
        self.assertEqual(comparison["change"], 100)
        self.assertEqual(comparison["flat"]["change"], 0)
        self.assertTrue(comparison["flag"])
        self.assertEqual(comparison["flat"]["ci"], (0, 0))

    def test_mixed_periods_fast_and_writes_are_never_priced(self):
        doc = week({ASTRA: 100000, SOL: 400000})
        target, other = (r["activity"][0] for r in doc["spans"][:2])
        for i, (status, activities) in enumerate(
            [
                ("mixed", [other, target]),
                ("excluded", [dict(target, speed="priority")]),
                ("excluded", [dict(target, writes=200)]),
            ]
        ):
            doc["spans"].append(
                dict(
                    doc["spans"][-1],
                    start=20 + 10 * i,
                    end=30 + 10 * i,
                    status=status,
                    activity=activities,
                )
            )
        rows = dict(series(validate(encode(doc))))
        self.assertEqual(len(rows), 2)
        for v in rows.values():
            self.assertEqual((v["points"], v["api"]), (20, 0.08))


class MatchedCommunity(TestCase):
    def test_later_weeks_cannot_revoke_an_earlier_signal_or_model_comparison(self):
        docs = {}
        for i in range(15):
            day = str(date.fromisoformat(W1) + timedelta(weeks=i))
            for who in range(10):
                amount = (100_000 if not i else 80_000) + who
                docs[day, who, ALL] = week({ASTRA: amount, SOL: 5 * amount + i}, day)
            if day == W3:
                first = summary(docs, 200)
        last = summary(docs, 200)
        self.assertEqual(last["method"], "community-v2")
        self.assertEqual(first["weekly"], [r for r in last["weekly"] if r["week"] <= W3])
        self.assertEqual(first["comparisons"], last["comparisons"][:3])
        self.assertTrue(first["weekly"][1]["flag"])
        self.assertTrue(first["weekly"][2]["follow_up"]["confirmed"])
        self.assertTrue(first["comparisons"][0]["flag"])
        # Two models have both a one-week and a two-week test ending in W3.
        follow = first["weekly"][2]["follow_up"]
        self.assertEqual(follow["adjusted"], 4 * follow["p"])

    def test_two_small_drops_are_visible_without_a_one_week_signal(self):
        docs = {
            (day, who, ALL): week({ASTRA: amount + who}, day)
            for day, amount in ((W1, 100000), (W2, 91000), (W3, 82810))
            for who in range(10)
        }
        rows = summary(docs, 200)["weekly"]
        self.assertFalse(any(r["flag"] for r in rows))
        self.assertTrue(rows[-1]["follow_up"]["flag"])
        self.assertFalse(rows[-1]["follow_up"]["confirmed"])
        text = report(docs)
        self.assertIn("Two-week signal", text)
        self.assertIn("-17.2%", text)
        self.assertNotIn("Repeated", text)

    def test_legacy_observations_cannot_change_current_signal_tests(self):
        docs = {
            (day, who, ALL): week({ASTRA: amount + who}, day, plan="plus")
            for day, amount in ((W1, 100000), (W2, 80000))
            for who in range(10)
        }
        expected = summary(docs, 200)["weekly"][-1]
        for day, amount in [(W1, 100000), (W2, 140000)]:
            for who in range(12):
                doc = legacy(2, amount=amount + who)
                doc["week"] = day
                docs[day, who + 100, ASTRA] = doc
        actual = summary(docs, 200)["weekly"][-1]
        self.assertEqual(actual["paired"], 10)
        self.assertEqual(actual["adjusted"], expected["adjusted"])

    def test_meter_threshold_needs_twenty_points_and_two_days_of_movement(self):
        for rises, eligible in [((10, 9), False), ((10, 10), True), ((20, 0), False)]:
            doc = week({ASTRA: 100000})
            for span, rise in zip(doc["spans"], rises):
                span["end"] = rise
            _, row = next(series(validate(encode(doc))))
            self.assertEqual(row["eligible"], eligible)

    def test_price_comparison_pairs_the_same_person_plan_week_and_meter(self):
        docs = {}
        for i in range(12):
            doc = week({ASTRA: 100000 + i, SOL: 4 * (100000 + i)})
            if i >= 10:
                doc["spans"][1]["activity"][0]["context"] = "unknown"
            docs[W1, i, ALL] = validate(encode(doc))
        for i in range(12, 30):
            docs[W1, i, ALL] = week({SOL: 50_000_000 + i})
            docs[W2, i, ALL] = week({ASTRA: 40000 + i}, W2)
        other = week({ASTRA: 50000}, plan="plus")
        other["spans"] += week({SOL: 100000}, meter="five_hour")["spans"]
        other["spans"] += week({ASTRA: 160000})["spans"]
        docs[W1, 30, ALL] = validate(encode(other))
        result = summary(docs, 500)
        (pair,) = result["comparisons"]
        self.assertEqual((pair["both"], pair["paired"], pair["change"]), (12, 10, 0))
        self.assertEqual(pair["adjusted"], 1)
        self.assertFalse(pair["flag"])
        self.assertEqual(pair["ci"], (0, 0))
        self.assertEqual(summary(dict(reversed(docs.items())), 500), result)
        del docs[W1, 0, ALL]
        (small,) = summary(docs, 500)["comparisons"]
        self.assertEqual(small["paired"], 9)
        self.assertNotIn("ci", small)

    def test_exact_ten_percent_is_material_in_both_directions(self):
        # $0.088 vs $0.080 per point can look like 9.999999999999993%.
        for amount, expected, signal in [
            (440000, 10, True),
            (360000, -10, True),
            (439996, 9.999, False),
        ]:
            with self.subTest(amount=amount):
                docs = {(W1, i, ALL): week({ASTRA: 100000, SOL: amount}) for i in range(10)}
                (row,) = summary(docs, 200)["comparisons"]
                self.assertEqual(row["flag"], signal)
                self.assertAlmostEqual(row["change"], expected)

    def test_all_pairs_share_a_correction_separate_from_the_time_tests(self):
        # Every one of 28 contrasts has 10 positive differences. Adjusting all
        # 28 comparisons changes the unadjusted 0.00195 to just over 0.05.
        amounts = {
            m: 800000 * (i + 1) // PRICE_CARDS[REFERENCE][m][0].uncached
            for i, m in enumerate(MODELS)
        }
        docs = {(W1, i, ALL): week(amounts) for i in range(10)}
        rows = summary(docs, 200)["comparisons"]
        self.assertEqual(len(rows), 28)
        self.assertTrue(all(r["p"] < 0.05 < r["adjusted"] and not r["flag"] for r in rows))

    def test_reference_week_stays_fixed_and_confirmation_requires_a_fresh_week(self):
        docs = {
            (w, i, ALL): week({ASTRA: amount + i}, w)
            for w, amount in ((W1, 100000), (W2, 80000), (W3, 80000))
            for i in range(12)
        }
        first, drop, stable = summary(docs, 500)["weekly"]
        self.assertNotIn("ci", first["baseline"])
        self.assertTrue(drop["flag"])
        self.assertFalse(stable["flag"])
        self.assertTrue(stable["follow_up"]["confirmed"])
        self.assertEqual(stable["baseline"]["week"], W1)
        self.assertAlmostEqual(stable["baseline"]["change"], -20, places=2)
        self.assertIn("Repeated", report(docs))
        for i in range(12):
            docs[W3, i, ALL] = week({ASTRA: 100000 + i}, W3)
        self.assertFalse(summary(docs, 500)["weekly"][-1]["follow_up"]["confirmed"])
        docs = {k: v for k, v in docs.items() if k[0] != W3}
        for i in range(12):
            docs[W4, i, ALL] = week({ASTRA: 80000 + i}, W4)
        last = summary(docs, 500)["weekly"][-1]
        self.assertEqual(last["paired"], 0)
        self.assertNotIn("follow_up", last)
        self.assertEqual(last["baseline"]["paired"], 12)

    def test_new_people_can_move_the_mean_without_a_paired_signal(self):
        docs = {(w, i, ALL): week({ASTRA: 100000}, w) for w in (W1, W2) for i in range(10)}
        heavy = week({ASTRA: 4_000_000}, W2)
        for span in heavy["spans"]:
            span["end"] = 40
        docs[W2, 10, ALL] = validate(encode(heavy))
        current = summary(docs, 500)["weekly"][-1]
        self.assertEqual(current["mean"], 200000 / 11)
        self.assertEqual(current["median"], 10000)
        self.assertEqual(current["change"], 0)
        self.assertFalse(current["flag"])
        self.assertIn("mean_ci", current)

    def test_bootstrap_matches_direct_resampling_for_odd_and_even_cohorts(self):
        for n in (10, 11):
            rng = Random(f"community-v1/{n}")
            values = [i * i for i in range(n)]
            samples = [rng.choices(values, k=n) for _ in range(500)]
            self.assertEqual(
                median_interval(values, 500), interval([median(v) for v in samples], 500)
            )
            self.assertEqual(mean_interval(values, 500), interval([fmean(v) for v in samples], 500))

    def test_json_includes_aggregates_only_and_marks_a_private_overlay(self):
        with TemporaryDirectory() as d, patch.object(observatory, "ROOT", Path(d)):
            root = Path(d)
            candidate = root / "week-fixture.json"
            candidate.write_bytes(encode(week({ASTRA: 100000, SOL: 400000})))
            args = observatory.parser().parse_args(
                [
                    "community",
                    "--json",
                    "--personal",
                    d,
                    "--github-id",
                    "9999999",
                    "--out",
                    str(root / "no"),
                ]
            )
            with redirect_stdout(StringIO()) as out:
                observatory.community(args)
            data = json.loads(out.getvalue())
            self.assertTrue(data["private"])
            self.assertEqual(data["contributor_weeks"], 1)
            self.assertEqual(data["comparisons"][0]["paired"], 1)
            for value in [participant(9999999), "9999999", "spans", str(root)]:
                self.assertNotIn(value, out.getvalue())
            args.json, args.stdout = False, True
            with redirect_stdout(StringIO()) as out:
                observatory.community(args)
            self.assertTrue(out.getvalue().startswith("**Private comparison."))
            self.assertTrue(out.getvalue().rstrip().endswith(REPORT_FOOTER.rstrip()))
            self.assertEqual(list(root.iterdir()), [candidate])
