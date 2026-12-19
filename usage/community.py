"""Week-over-week comparisons use one paired observation per contributor."""

from collections import defaultdict
from datetime import date
from math import comb
from random import Random
from statistics import median

from .data import DAYS, series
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
    """Holm family across the eligible comparisons in this report."""
    floor = 0.0
    for i, test in enumerate(sorted(tests, key=lambda r: r["p"])):
        floor = max(floor, min(1.0, (len(tests) - i) * test["p"]))
        test["adjusted"] = floor
        lo, hi = test["ci"]
        test["flag"] = abs(test["change"]) >= MATERIAL and (hi < 0 or lo > 0) and floor <= 0.05


def analyse(docs, draws=DRAWS):
    groups = defaultdict(dict)
    thin = 0
    for (week, who, _), doc in docs.items():
        for (model, plan, meter), item in series(doc):
            if item["eligible"]:
                groups[model, plan, meter, week][who] = item["rate"], doc["schema"] >= 3
            else:
                thin += 1
    results, tests = [], []
    for (model, plan, meter, week), now in sorted(groups.items()):
        previous = (date.fromisoformat(week) - DAYS).isoformat()
        old = groups.get((model, plan, meter, previous), {})
        # v1/v2 clients missed Fast settings recorded outside turn_context.
        common = now.keys() & old.keys()
        matched = sorted(i for i in common if now[i][1] == old[i][1])
        deltas = [100 * (now[i][0] - old[i][0]) / old[i][0] for i in matched]
        row = dict(
            model=model,
            plan=plan,
            meter=meter,
            week=week,
            n=len(now),
            median=median(rate for rate, _ in now.values()),
            incompatible=len(common) - len(matched),
            paired=len(matched),
            change=median(deltas) if matched else None,
            flag=False,
        )
        if len(matched) >= MIN_PAIRS:
            rng = Random(week + model + plan + meter)
            row["ci"] = interval(
                [median(rng.choices(deltas, k=len(deltas))) for _ in range(draws)], draws
            )
            row["p"] = sign_test(deltas)
            tests.append(row)
        results.append(row)
    adjust(tests)
    return results, thin


def report(docs):
    results, thin = analyse(docs)
    lines = [
        "# Community trends",
        "",
        "One vote per contributor within each model, plan and meter. Weeks start Monday GMT.",
        f"{len({(w, p) for w, p, _ in docs})} contributor-weeks received. {thin} samples below the coverage threshold.",
        "",
        "| Week | Model | Plan | Meter | People | Median weighted per 1% | Matched | Paired change | 95% interval | Adjusted p | Result |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in results:
        ci = ("%+.1f%% to %+.1f%%" % r["ci"]) if "ci" in r else "—"
        change = f"{r['change']:+.1f}%" if r["paired"] else "—"
        p = f"{r['adjusted']:.4g}" if "adjusted" in r else "—"
        label = "Signal" if r["flag"] else ("No signal" if "ci" in r else "Exploratory")
        lines.append(
            f"| {r['week']} | {r['model']} | {r['plan']} | {r['meter']} | {r['n']} | {r['median']:,.0f} | "
            f"{r['paired']} | {change} | {ci} | {p} | {label} |"
        )
    skipped = sum(r["incompatible"] for r in results)
    if skipped:
        lines.extend(
            [
                "",
                f"Excluded {skipped} comparisons across the v3 speed-detection change. "
                "The individual weekly medians still include those observations.",
            ]
        )
    if not results:
        lines.extend(["", "No eligible contributor-weeks yet. No trend can be inferred."])
    lines.extend(
        [
            "",
            "Each change is the median of individual changes from the preceding week. "
            "A negative change means fewer weighted tokens per 1%.",
            "Signals require 10+ matched people, a median shift of at least 10%, a paired 95% interval "
            "excluding zero and a two-sided sign test with Holm-adjusted p ≤ 0.05. "
            "This screens voluntary reports. It cannot establish a change in provider policy.",
        ]
    )
    return "\n".join(lines) + "\n"
