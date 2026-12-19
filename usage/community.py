"""Matched community comparisons. Only aggregate results leave this module."""

from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
from itertools import combinations
from math import comb
from random import Random
from statistics import fmean, median

from .data import DAYS, series
from .models import MODELS
from .pricing import REFERENCE
from .stats import DRAWS, interval

MIN_PAIRS = 10
MATERIAL = 10.0


def sign_test(changes):
    # Conditional two-sided exact sign test, omitting zero differences.
    positive = sum(d > 0 for d in changes)
    negative = sum(d < 0 for d in changes)
    n = positive + negative
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(positive, negative) + 1)) / (2**n))


def adjust(tests):
    """Holm correction within one predeclared family."""
    floor = 0.0
    for i, test in enumerate(sorted(tests, key=lambda r: r["p"])):
        floor = max(floor, min(1.0, (len(tests) - i) * test["p"]))
        test["adjusted"] = floor
        lo, hi = test["ci"]
        test["flag"] = (
            round(abs(test["change"]), 12) >= MATERIAL and (hi < 0 or lo > 0) and floor <= 0.05
        )


@lru_cache(maxsize=128)
def _median_ranks(n, draws):
    """Bootstrap sorted contributors once per sample size, keeping just the middle ranks."""
    rng = Random(f"community-v1/{n}")
    ranks = Counter()
    for _ in range(draws):
        sample = sorted(rng.choices(range(n), k=n))
        ranks[sample[(n - 1) // 2], sample[n // 2]] += 1
    return ranks


def median_interval(values, draws):
    ordered = sorted(values)
    medians = []
    for (left, right), count in _median_ranks(len(ordered), draws).items():
        medians.extend([(ordered[left] + ordered[right]) / 2] * count)
    return interval(medians, draws)


def mean_interval(values, draws):
    # Resample one whole account rate at a time. Sorting makes input order immaterial.
    ordered = sorted(values)
    n = len(ordered)
    rng = Random(f"community-v1/{n}")
    return interval([fmean(rng.choices(ordered, k=n)) for _ in range(draws)], draws)


def _change(before, after):
    # Remove floating-point dust at ties before the sign test and at the 10% boundary.
    return round(100 * (after - before) / before, 12)


def _paired(changes, draws, tests=None):
    result = dict(paired=len(changes), change=median(changes) if changes else None, flag=False)
    if len(changes) >= MIN_PAIRS:
        result["ci"] = median_interval(changes, draws)
        if tests is not None:
            result["p"] = sign_test(changes)
            tests.append(result)
    return result


def _weekly(model, plan, meter, weeks, draws, tests):
    rows = []
    base = None
    for week, now in sorted(weeks.items()):
        monday = date.fromisoformat(week)
        previous = weeks.get(str(monday - DAYS), {})
        common = previous.keys() & now.keys()
        # Older collectors missed Fast settings recorded outside turn_context.
        matched = [i for i in common if previous[i]["v3"] == now[i]["v3"]]
        changes = [_change(previous[i]["rate"], now[i]["rate"]) for i in matched]
        row = _paired(changes, draws, tests)
        row.update(
            model=model,
            plan=plan,
            meter=meter,
            week=week,
            n=len(now),
            incompatible=len(common) - len(matched),
        )
        priced = [v for v in now.values() if v["api"] is not None]
        row["priced"] = len(priced)
        for field, label in (
            ("rate", "median"),
            ("raw", "raw"),
            ("api", "api"),
            ("flat_api", "flat_api"),
        ):
            values = [v[field] for v in (priced if field in ("api", "flat_api") else now.values())]
            row[label] = median(values) if values else None
            if len(values) >= MIN_PAIRS:
                row[label + "_ci"] = median_interval(values, draws)
            if field in ("rate", "api"):
                mean_label = "mean" if field == "rate" else "api_mean"
                row[mean_label] = fmean(values) if values else None
                if len(values) >= MIN_PAIRS:
                    row[mean_label + "_ci"] = mean_interval(values, draws)

        # This is a descriptive, fixed reference. A change of participants alone
        # must never look like a change in the subscription.
        current = {i: v["rate"] for i, v in now.items() if v["v3"]}
        if base is None and len(current) >= MIN_PAIRS:
            base = week, current
        if base:
            start, rates = base
            deltas = [_change(rates[i], current[i]) for i in rates.keys() & current.keys()]
            row["baseline"] = dict(week=start, **_paired(deltas, draws))
            if week == start:
                # Comparing a person with themselves at the same instant is exact by definition.
                row["baseline"].pop("ci")

        # Pre-compute every eligible two-week check before applying Holm. A flat
        # week after a drop can confirm that drop without another fall.
        old = weeks.get(str(monday - 2 * DAYS), {})
        returning = [i for i in matched if i in old and old[i]["v3"] == now[i]["v3"]]
        if len(returning) >= MIN_PAIRS:
            deltas = [_change(old[i]["rate"], now[i]["rate"]) for i in returning]
            follow = _paired(deltas, draws, tests)
            follow["week"] = str(monday - 2 * DAYS)
            follow["initial"] = median(
                _change(old[i]["rate"], previous[i]["rate"]) for i in returning
            )
            row["follow_up"] = follow
        rows.append(row)
    return rows


def _comparisons(by_week, draws):
    results, tests = [], []
    for (plan, meter, week), models in sorted(by_week.items()):
        # Registry order fixes the reference for each pair, even without Astra.
        for ref, model in combinations((m for m in MODELS if m in models), 2):
            a, b = models[ref], models[model]
            common = a.keys() & b.keys()
            if not common:
                continue
            ids = [i for i in common if a[i]["api"] is not None and b[i]["api"] is not None]
            changes = [_change(a[i]["api"], b[i]["api"]) for i in ids]
            flat = [_change(a[i]["flat_api"], b[i]["flat_api"]) for i in ids]
            row = _paired(changes, draws, tests)
            row.update(
                plan=plan,
                meter=meter,
                week=week,
                model=model,
                reference=ref,
                both=len(common),
                flat=_paired(flat, draws),
            )
            results.append(row)
    adjust(tests)
    return results


def summary(docs, draws=DRAWS):
    series_groups = defaultdict(lambda: defaultdict(dict))
    by_week = defaultdict(lambda: defaultdict(dict))
    thin = 0
    for (week, who, _), doc in docs.items():
        for (model, plan, meter), item in series(doc):
            if not item["eligible"]:
                thin += 1
                continue
            item["v3"] = doc["schema"] >= 3
            series_groups[model, plan, meter][week][who] = item
            by_week[plan, meter, week][model][who] = item
    rows, tests = [], []
    for key, weeks in sorted(series_groups.items()):
        rows.extend(_weekly(*key, weeks, draws, tests))
    adjust(tests)
    for index, row in enumerate(rows):
        follow = row.get("follow_up")
        if follow:
            previous = rows[index - 1]
            follow["prior_signal"] = previous["flag"]
            follow["confirmed"] = (
                previous["flag"]
                and follow["flag"]
                and round(abs(follow["initial"]), 12) >= MATERIAL
                and previous["change"] * follow["change"] > 0
                and follow["initial"] * follow["change"] > 0
            )
    return dict(
        method="community-v1",
        api_prices=REFERENCE,
        draws=draws,
        through_week=max((w for w, _, _ in docs), default=None),
        contributor_weeks=len({(w, person) for w, person, _ in docs}),
        thin=thin,
        weekly=rows,
        comparisons=_comparisons(by_week, draws),
    )


def analyse(docs, draws=DRAWS):
    """Existing callers only need the per-week rows and coverage count."""
    result = summary(docs, draws)
    return result["weekly"], result["thin"]


def _quantity(row, name, unit=""):
    def fmt(x):
        if unit == "$":
            return f"${x:,.2f}" if x >= 0.01 else f"${x:.3g}"
        return f"{x:,.0f}"

    if row[name] is None:
        return "—"
    value = fmt(row[name])
    ci = row.get(name + "_ci")
    if ci:
        value += f" ({fmt(ci[0])} to {fmt(ci[1])})"
    return value


def _delta(row):
    if row["change"] is None:
        return "—"
    value = f"{row['change']:+.1f}%"
    if "ci" in row:
        value += " (%+.1f%% to %+.1f%%)" % row["ci"]
    return value


def _verdict(row):
    if "adjusted" not in row:
        return "Exploratory"
    return ("Signal" if row["flag"] else "No signal") + f" (p = {row['adjusted']:.4g})"


def _scope(row):
    return f"{row['week']} | {row['model']} | {row['plan']} | {row['meter']}"


def report(docs):
    data = summary(docs)
    rows = data["weekly"]
    lines = [
        "# Community trends",
        "",
        f"{data['contributor_weeks']} contributor-weeks received. "
        f"{data['thin']} model, plan and meter samples fell below 20 points or two active days.",
        "Weeks start Monday GMT. Weekly and five-hour limits are separate.",
    ]
    if not rows:
        return "\n".join(
            lines + ["", "No eligible contributor-weeks yet. No trend can be inferred.", ""]
        )

    lines += [
        "",
        "## What 1% bought",
        "",
        "Each person counts once. Values are medians unless labelled mean. Ranges are 95% confidence intervals. "
        "The API columns price the same work in USD using the fixed Standard rates from "
        f"{REFERENCE}. The last column applies short rates to every request. "
        "All three omit people with unknown request sizes or missing prices for that model and week.",
        "",
        "| Week | Model | Plan | Meter | People | Raw tokens | Weighted tokens | Mean weighted | Priced | API USD | Mean API USD | Short rates only |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| {_scope(r)} | {r['n']} | {_quantity(r, 'raw')} | {_quantity(r, 'median')} | "
            f"{_quantity(r, 'mean')} | {r['priced']} | {_quantity(r, 'api', '$')} | "
            f"{_quantity(r, 'api_mean', '$')} | {_quantity(r, 'flat_api', '$')} |"
        )
    lines += [
        "",
        "## Changes in weighted tokens per 1%",
        "",
        "Each change compares the same people in two weeks. A negative change means fewer tokens. "
        "The baseline is the first week with 10 eligible v3 contributors for that series.",
        "",
        "| Week | Model | Plan | Meter | Matched | From previous week | Result | Baseline | Matched to baseline | From baseline |",
        "|---|---|---|---|---:|---:|---|---|---:|---:|",
    ]
    for r in rows:
        b = r.get("baseline")
        comparison = f"{b['week']} | {b['paired']} | {_delta(b)}" if b else "— | — | —"
        lines.append(
            f"| {_scope(r)} | {r['paired']} | {_delta(r)} | {_verdict(r)} | {comparison} |"
        )

    skipped = sum(r["incompatible"] for r in rows)
    if skipped:
        lines += [
            "",
            f"Excluded {skipped} comparisons across the v3 speed-detection change. "
            "Individual weekly medians still include those observations.",
        ]
    checks = [r for r in rows if r.get("follow_up", {}).get("prior_signal")]
    if checks:
        lines += [
            "",
            "### Checking last week’s signals",
            "",
            "The same people contributed in all three weeks. We compare this week with the week before the signal.",
            "",
            "| Week | Model | Plan | Meter | Before signal | Matched | Change | Follow-up |",
            "|---|---|---|---|---|---:|---:|---|",
        ]
        for r in checks:
            f = r["follow_up"]
            label = "Repeated" if f["confirmed"] else "Unconfirmed"
            lines.append(f"| {_scope(r)} | {f['week']} | {f['paired']} | {_delta(f)} | {label} |")
    lines += [
        "",
        "## Does 1% buy the same API value on different models?",
        "",
        "We compare each person’s API value per 1% on both models in the same week. "
        "A positive change means the first model bought more API value than the reference. "
        "The short-rate check uses the same people. An interval spanning zero leaves the difference uncertain.",
    ]
    if data["comparisons"]:
        lines += [
            "",
            "| Week | Model | Plan | Meter | Reference | Priced / both | API value difference | Short rates only | Result |",
            "|---|---|---|---|---|---:|---:|---:|---|",
        ]
        for r in data["comparisons"]:
            lines.append(
                f"| {_scope(r)} | {r['reference']} | {r['paired']} / {r['both']} | "
                f"{_delta(r)} | {_delta(r['flat'])} | {_verdict(r)} |"
            )
    else:
        lines += ["", "No one qualified on two models for the same plan, meter and week."]
    lines += [
        "",
        "Intervals need at least 10 people. Signals require 10 or more matched people, "
        "a median difference of at least 10%, a 95% interval excluding zero and a Holm-adjusted "
        "sign-test p-value at most 0.05. Baseline and short-rate checks are descriptive. "
        "Only a repeat in the following week corroborates a weekly signal. "
        "These voluntary reports cannot establish the subscription formula or a change in policy.",
    ]
    return "\n".join(lines) + "\n"
