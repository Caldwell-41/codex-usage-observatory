"""Matched community comparisons. Only aggregate results leave this module."""

from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
from itertools import combinations
from math import comb
from random import Random
from statistics import fmean, median

from .data import DAY, WEEK, dates, series, windows
from .models import MODELS
from .pricing import REFERENCE
from .stats import DRAWS, interval

MIN_PAIRS = 10
MATERIAL = 10.0
METHOD = "community-v3"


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
        start_date = date.fromisoformat(week)
        previous = weeks.get(str(start_date - WEEK), {})
        common = previous.keys() & now.keys()
        # Only comparable collectors can contribute to a published signal.
        matched = [i for i in common if previous[i]["comparable"] and now[i]["comparable"]]
        changes = [_change(previous[i]["rate"], now[i]["rate"]) for i in matched]
        row = _paired(changes, draws, tests[week])
        row.update(
            model=model,
            plan=plan,
            meter=meter,
            week=week,
            ending=str(start_date + 6 * DAY),
            n=len(now),
            incompatible=len(common) - len(matched),
        )
        daily = [v["daily"] for v in now.values() if v.get("daily") is not None]
        row["daily_n"] = len(daily)
        row["daily_mean"] = fmean(sorted(daily)) if daily else None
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
        current = {i: v["rate"] for i, v in now.items() if v["comparable"]}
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
        old = weeks.get(str(start_date - 2 * WEEK), {})
        returning = [i for i in matched if i in old and old[i]["comparable"]]
        if len(returning) >= MIN_PAIRS:
            deltas = [_change(old[i]["rate"], now[i]["rate"]) for i in returning]
            follow = _paired(deltas, draws, tests[week])
            follow["week"] = str(start_date - 2 * WEEK)
            follow["initial"] = median(
                _change(old[i]["rate"], previous[i]["rate"]) for i in returning
            )
            row["follow_up"] = follow
        rows.append(row)
    return rows


def _comparisons(by_week, draws):
    results, tests = [], defaultdict(list)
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
            row = _paired(changes, draws, tests[week])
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
    for family in tests.values():
        adjust(family)
    return results


def summary(docs, draws=DRAWS, *, private=False):
    series_groups = defaultdict(lambda: defaultdict(dict))
    by_week = defaultdict(lambda: defaultdict(dict))
    thin = 0
    observed = set()
    for who, week, doc, models in windows(docs):
        daily = {}
        if doc["schema"] == 4:
            last = [r for r in doc["spans"] if r["day"] == 6]
            daily = dict(series(dict(schema=4, spans=last)))
        observed.add((week, who))
        for key, item in series(doc):
            model, plan, meter = key
            if model not in models or not item["eligible"]:
                thin += 1
                continue
            item["comparable"] = doc["schema"] >= 3
            item["daily"] = daily.get(key, {}).get("rate")
            series_groups[key][week][who] = item
            by_week[plan, meter, week][model][who] = item
    # Adjust within each ending date, independently of future data.
    rows, tests = [], defaultdict(list)
    for key, weeks in sorted(series_groups.items()):
        rows.extend(_weekly(*key, weeks, draws, tests))
    for family in tests.values():
        adjust(family)
    lookup = {(r["model"], r["plan"], r["meter"], r["week"]): r for r in rows}
    for row in rows:
        follow = row.get("follow_up")
        if follow:
            prior = str(date.fromisoformat(row["week"]) - WEEK)
            previous = lookup[row["model"], row["plan"], row["meter"], prior]
            follow["prior_signal"] = previous["flag"]
            follow["confirmed"] = (
                previous["flag"]
                and follow["flag"]
                and round(abs(follow["initial"]), 12) >= MATERIAL
                and previous["change"] * follow["change"] > 0
                and follow["initial"] * follow["change"] > 0
            )
    return dict(
        method=METHOD,
        private=private,
        api_prices=REFERENCE,
        draws=draws,
        rolling=any(d["schema"] == 4 for d in docs.values()),
        through_day=max((str(dates(d)[-1]) for d in docs.values()), default=None),
        contributor_weeks=len(observed),
        thin=thin,
        weekly=rows,
        comparisons=_comparisons(by_week, draws),
    )


def analyse(docs, draws=DRAWS):
    """Existing callers only need the per-week rows and coverage count."""
    result = summary(docs, draws)
    return result["weekly"], result["thin"]


def quantity(row, name, unit=""):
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
    return ("Signal" if row["flag"] else "No signal") + f" (adjusted p = {row['adjusted']:.4g})"


def _scope(row):
    return f"{row['week']} | {row['model']} | {row['plan']} | {row['meter']}"


def two_week_result(follow):
    label = "Two-week signal" if follow["flag"] else "No two-week signal"
    if follow["prior_signal"]:
        label += " · " + (
            "Repeated prior signal" if follow["confirmed"] else "Prior signal unconfirmed"
        )
    return label


def report(docs, *, private=False):
    data = summary(docs, private=private)
    rows = data["weekly"]
    lines = ["**Private comparison. May include unsubmitted dates.**", ""] if private else []
    lines += [
        "# Community trends",
        "",
        (
            f"{data['contributor_weeks']} complete seven-day account windows. "
            f"{data['thin']} samples lacked model coverage, 20 points or two active days."
        ),
        f"Method `{METHOD}`. Seven-day windows use GMT. Weekly and five-hour limits are separate.",
    ]
    if not rows:
        return "\n".join(
            lines + ["", "No eligible seven-day windows yet. No trend can be inferred.", ""]
        )

    lines += [
        "",
        "## What 1% bought",
        "",
        (
            "Each person counts once. Values are medians unless labelled mean. Ranges are approximate 95% bootstrap intervals. "
            "A few large values can pull the mean above the median. Small or uneven samples can make intervals too narrow. "
            "The API columns price the same work in USD using the fixed Standard rates from "
            f"{REFERENCE}. The last column applies short rates to every request. "
            "All three omit people with unknown request sizes or missing prices for that model and week."
        ),
        "",
        "| Starting GMT | Model | Plan | Meter | People | Raw tokens | Weighted tokens | Mean weighted | Priced | API USD | Mean API USD | Short rates only |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| {_scope(r)} | {r['n']} | {quantity(r, 'raw')} | {quantity(r, 'median')} | "
            f"{quantity(r, 'mean')} | {r['priced']} | {quantity(r, 'api', '$')} | "
            f"{quantity(r, 'api_mean', '$')} | {quantity(r, 'flat_api', '$')} |"
        )
    lines += [
        "",
        "## Changes in weighted tokens per 1%",
        "",
        (
            "Each change compares the same people in two weeks. A negative change means fewer tokens. "
            "The baseline is the first week with 10 eligible v3 or v4 contributors for that series."
        ),
        "",
        "| Starting GMT | Model | Plan | Meter | Matched | From previous week | Result | Baseline | Matched to baseline | From baseline |",
        "|---|---|---|---|---:|---:|---|---|---:|---:|",
    ]
    for r in rows:
        b = r.get("baseline")
        comparison = f"{b['week']} | {b['paired']} | {_delta(b)}" if b else "— | — | —"
        lines.append(
            f"| {_scope(r)} | {r['paired']} | {_delta(r)} | {_verdict(r)} | {comparison} |"
        )

    if data["rolling"]:
        lines += [
            "", "### Daily observations", "",
            "Daily values include only accounts eligible for the seven days ending on that date "
            "with isolated movement that day. Adjacent seven-day windows share six days.", "",
            "| Day GMT | Model | Plan | Meter | Accounts | Mean weighted tokens per 1% |",
            "|---|---|---|---|---:|---:|",
        ]
        for r in rows:
            lines.append(
                f"| {r['ending']} | {r['model']} | {r['plan']} | {r['meter']} | "
                f"{r['daily_n']} | {quantity(r, 'daily_mean')} |"
            )
    skipped = sum(r["incompatible"] for r in rows)
    if skipped:
        lines += [
            "",
            (
                f"Excluded {skipped} comparisons involving older speed detection. "
                "Weekly levels still include those observations. Signals use v3 and v4 measurements only."
            ),
        ]
    checks = [r for r in rows if "follow_up" in r]
    if checks:
        lines += [
            "",
            "### Changes over two weeks",
            "",
            (
                "We compare the first and last of three consecutive weeks for the same people. "
                "Two smaller moves can add up to a signal. A repeated signal also confirms the prior week’s shift."
            ),
            "",
            "| Last window starts | Model | Plan | Meter | First window starts | Matched | Change | Adjusted p | Result |",
            "|---|---|---|---|---|---:|---:|---:|---|",
        ]
        for r in checks:
            f = r["follow_up"]
            lines.append(
                f"| {_scope(r)} | {f['week']} | {f['paired']} | {_delta(f)} | "
                f"{f['adjusted']:.4g} | {two_week_result(f)} |"
            )
    lines += [
        "",
        "## Does 1% buy the same API value on different models?",
        "",
        (
            "We compare each person’s API value per 1% on both models in the same week. "
            "A positive change means the first model bought more API value than the reference. "
            "The short-rate check prices the same people’s work as short requests. "
            "If all calls were short, the result is identical. An interval spanning zero leaves the difference uncertain."
        ),
    ]
    if data["comparisons"]:
        lines += [
            "",
            "| Starting GMT | Model | Plan | Meter | Reference | Priced / both | API value difference | Short rates only | Result |",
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
        (
            "Intervals need at least 10 people. Signals require 10 or more matched people, "
            "a median difference of at least 10%, a 95% interval excluding zero and a Holm-adjusted "
            "sign-test p-value at most 0.05. We adjust separately for each ending week, "
            "once for time comparisons and once for model pairs. Baseline and short-rate checks are descriptive. "
            "Looking across overlapping dates increases the chance of a false alarm. Only a repeat in the following week corroborates a weekly signal. "
            "These voluntary reports cannot establish the subscription formula or a change in policy."
        ),
    ]
    return "\n".join(lines) + "\n"
