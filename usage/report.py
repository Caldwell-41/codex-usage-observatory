"""Private reports and a standalone SVG figure generated from measured rows."""

from collections import Counter
from math import sqrt
from random import Random
from xml.sax.saxutils import escape

from .collect import stamp
from .models import ALL, MODELS, V1_MODEL, Weights, model_of
from .stats import compare, group, rate, sums, work_hours


def number(value):
    return f"{value:,.0f}" if value is not None else "—"


def bounds(ci):
    return "–".join(map(number, ci)) if ci else "insufficient data"


def change(value, ci):
    if value is None:
        return "insufficient data"
    text = f"{value:+.1f}%"
    if ci:
        text += f" ({ci[0]:+.1f}% to {ci[1]:+.1f}%)"
    return text


def predictive_error(rows):
    """Hold out each whole reset window and score 12-reading totals."""
    samples = []
    for part in group(rows, lambda r: (r.window, r.segment)).values():
        for i in range(11, len(part)):
            s = sums(part[i - 11 : i + 1])
            samples.append((part[i].window, s["points"], s["raw"], s["weighted"]))
    errors = [[], []]
    for window in {x[0] for x in samples}:
        train = [x for x in samples if x[0] != window]
        test = [x for x in samples if x[0] == window]
        if not train:
            return None
        for j in (2, 3):
            denom = sum(x[j] ** 2 for x in train)
            if not denom:
                return None
            slope = sum(x[1] * x[j] for x in train) / denom
            errors[j - 2].extend((x[1] - slope * x[j]) ** 2 for x in test)
    return [sqrt(sum(e) / len(e)) for e in errors] if samples else None


def office_table(rows, rng):
    data, activity = work_hours(rows, rng)
    if not data:
        return ["", "Time-zone data unavailable. Install tzdata for working-hour comparisons."]
    table = [
        "",
        "### Working hours",
        "",
        "Weekdays 09:00–17:00 local time, UK and US Eastern through Pacific. "
        "The intervals describe differences from neither region.",
        "",
        "| Region | Points | Weighted per 1% | Difference (95% interval) |",
        "|---|---:|---:|---:|",
    ]
    for name in ("Neither", "UK only", "Both", "US only", "Either"):
        d = data[name]
        rel = change(d["change"], d["ci"]) if name != "Neither" else "Reference"
        table.append(f"| {name} | {d['points']} | {number(d['rate'])} | {rel} |")
    if activity is not None:
        table.extend(
            [
                "",
                f"Weighted tokens per observed ten minutes during either region’s hours changed by "
                f"{activity:+.1f}% relative to outside both. Service load is unknown.",
            ]
        )
    return table


def personal(rows, issues, start, end, model):
    """Produce separate local reports from one account timeline."""
    if model != ALL and any(r.calls and not r.reason for r in rows):
        return describe(rows, issues, start, end)
    if not rows:
        raise ValueError("No meter readings in the selected period")
    lines = [
        "# Private usage summary",
        "",
        f"{stamp(start)} to {stamp(end)} GMT. Each meter is counted independently.",
        "Mixed periods and nonstandard speeds are excluded from per-model rates.",
        "Missing speeds are provisionally counted as standard. Verify them before sharing.",
        "",
    ]
    lines.extend(f"- {k} — {v:,}" for k, v in sorted(issues.items()) if v)
    charts = {}
    names = sorted({key[0] for b in rows for key in b.activity})
    if not names:
        raise ValueError("No selected model activity with meter readings in this period")
    for name in names:
        selected = [b for b in rows if b.model == name]
        if not any(b.calls and not b.reason for b in selected):
            lines.extend(["", f"**{name}** — no isolated standard-speed observations."])
            continue
        body, figures = describe(selected, {}, start, end, prefix=name + "-")
        lines.extend(["", body])
        charts.update(figures)
    return "\n".join(lines) + "\n", charts


def describe(rows, issues, start, end, prefix=""):
    if not rows:
        raise ValueError("No meter readings in the selected period")
    model = model_of(rows)
    base, c_weight, o_weight = MODELS[model]
    cache, output = c_weight / base, o_weight / base
    rng = Random(271828)
    lines = [
        f"# Personal report · {model} · standard speed",
        "",
        f"{stamp(start)} to {stamp(end)} GMT, end excluded. Standard speed assumed where absent.",
        "",
        (
            "When the meter rises from 34% to 37%, you used three percentage points. "
            "We add usage across resets, so totals can exceed 100. Divide the included tokens "
            "by those points to get tokens per 1%."
        ),
        "",
        "Only supplied devices are covered. Missing devices, web chats or cloud work can bias the rates. "
        "Check that the inputs cover one account and all its activity.",
        "",
        f"Raw is input plus output. Weighted is uncached input + {cache:g} × cached input + {output:g} × output. "
        "Reasoning is included in output. The same weights apply to short and long requests. These weights are estimates.",
        "",
        "Intervals use 20,000 resamples of groups of six nearby observations. "
        "Short periods, whole percentages and unrecorded work limit precision. "
        "A missing interval means too little variation or activity.",
        "",
        "## Input checks",
        "",
    ]
    lines.extend(f"- {name} — {count:,}" for name, count in sorted(issues.items()) if count)
    if not issues:
        del lines[-2:]
    charts, totals = {}, {}
    for (plan, meter), all_rows in group(rows, lambda r: (r.plan, r.meter)).items():
        # A flat counter-only update is useful for the balance, not as a work sample.
        data = [r for r in all_rows if not r.reason and r.calls]
        if not data:
            continue
        result = rate(data, rng)
        totals[plan, meter] = result
        lines.extend(
            [
                "",
                f"## {plan} · {meter.replace('_', ' ')}",
                "",
                f"{result['calls']:,} target calls across {result['points']} percentage points. "
                f"Raw per 1% **{number(result['raw_rate'])}** (95% interval {bounds(result['raw_ci'])}). "
                f"Weighted per 1% **{number(result['rate'])}** (95% interval {bounds(result['ci'])}).",
                "",
                "| Token type | Recorded | Per 1% |",
                "|---|---:|---:|",
            ]
        )
        for label, key in [
            ("Uncached input", "uncached"),
            ("Cache reads", "cached"),
            ("Output including reasoning", "output"),
            ("Raw total", "raw"),
            ("Weighted total", "weighted"),
        ]:
            val = result[key]
            mean = val / result["points"] if result["points"] else None
            lines.append(f"| {label} | {number(val)} | {number(mean)} |")
        lines.extend(
            ["", f"Cache reads were {result['cached'] / result['raw']:.1%} of raw tokens."]
        )
        if result["rate"]:
            lines.append(
                f"Extrapolated full limit at this mix ≈ {100 * result['rate']:,.0f} weighted tokens."
            )
        counts = Counter(r.reason for r in all_rows if r.reason)
        for reason, n in counts.items():
            cut = [r for r in all_rows if r.reason == reason]
            lines.append(
                f"- Excluded {n} readings ({reason}), {sum(r.calls for r in cut)} target calls "
                f"and {sum(r.points for r in cut)} observed points."
            )
        windows = group(data, lambda r: r.window)
        labels = {k: i + 1 for i, k in enumerate(windows)}
        estimates = [rate(part, rng) for part in windows.values()]
        lines.extend(
            [
                "",
                "| Window | First retained 10 min (GMT) | Points | Weighted per 1% | 95% interval |",
                "|---|---|---:|---:|---:|",
            ]
        )
        for i, (part, d) in enumerate(zip(windows.values(), estimates), 1):
            lines.append(
                f"| {i} | {stamp(part[0].time)} | {d['points']} | {number(d['rate'])} | {bounds(d['ci'])} |"
            )
        hits = sum(any(r.end == 100 for r in part) for part in windows.values())
        lines.extend(["", f"Observed 100% in {hits} of {len(windows)} retained windows."])
        if len(windows) > 1:
            duration = 604800 if meter == "weekly" else 18000
            starts = ", ".join(stamp(w - duration) for w in list(windows)[1:])
            lines.append(f"Approximate window openings after the first (GMT) — {starts}.")
        if len(estimates) > 1:
            ratio, ci = compare(estimates[-1], estimates[0])
            if ratio:
                rel = change(100 * (ratio - 1), tuple(100 * (x - 1) for x in ci) if ci else None)
                lines.append(f"Last versus first window, weighted tokens per point {rel}.")
                first, last = list(windows.values())[0], list(windows.values())[-1]
                shifts = [
                    100
                    * (
                        sums(last, Weights(base, c, o))["rate"]
                        / sums(first, Weights(base, c, o))["rate"]
                        - 1
                    )
                    for c, o in (
                        (c_weight / 2, o_weight),
                        (c_weight * 2, o_weight),
                        (c_weight, o_weight / 2),
                        (c_weight, o_weight * 2),
                    )
                ]
                lines.append(
                    f"Halving or doubling each weight separately gave {min(shifts):+.1f}% to {max(shifts):+.1f}%."
                )
        if meter == "weekly":
            error = predictive_error(data)
            if error:
                lines.extend(
                    [
                        "",
                        f"Held-out prediction error for 12-reading totals (RMSE in points) "
                        f"was {error[0]:.3f} raw and {error[1]:.3f} weighted.",
                    ]
                )
            lines.extend(office_table(data, rng))
        lines.extend(
            [
                "",
                "| GMT day | Window | Points | Weighted per 1% | 95% interval |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        daily = []
        for (day, w), part in group(data, lambda r: (r.day, r.window)).items():
            if not any(r.calls for r in part):
                continue
            d = rate(part, rng)
            lines.append(
                f"| {day} | {labels[w]} | {d['points']} | {number(d['rate'])} | {bounds(d['ci'])} |"
            )
            daily.append((day, labels[w], d["rate"], d["ci"]))
        charts[f"{prefix}{plan}-{meter}"] = chart(plan, meter, daily, model)
        lines.extend(["", f"[Daily chart]({prefix}{plan}-{meter}.svg)"])
    if not totals:
        raise ValueError(
            f"No paired standard {model} tokens and meter readings in the selected period."
        )
    if not any(v["rate"] for v in totals.values()):
        lines.extend(
            ["", "No positive meter movement. Collect more readings before estimating a rate."]
        )
    plus = totals.get(("plus", "weekly"))
    if plus and plus["rate"]:
        lines.extend(["", "## Comparison with Plus", ""])
        for (plan, meter), value in totals.items():
            if (plan, meter) == ("plus", "five_hour") and value["rate"]:
                lines.append(
                    f"- A full Plus five-hour allowance equates to {100 * value['rate'] / plus['rate']:.1f}% of a Plus week."
                )
            if meter == "weekly" and plan != "plus":
                ratio, ci = compare(value, plus)
                if ratio:
                    text = f"- {plan} / Plus weekly, {ratio:.2f}×"
                    if ci:
                        text += f" (95% interval {ci[0]:.2f}×–{ci[1]:.2f}×)"
                    lines.append(text + ". Short samples may be unrepresentative.")
    return "\n".join(lines) + "\n", charts


def chart(plan, meter, daily, model=V1_MODEL):
    """Static local report. Each plan and meter has its own zero-based scale."""
    high = max([ci[1] if ci else value or 0 for _, _, value, ci in daily] + [1])

    def x(v):
        return 250 + 610 * v / high

    height = 160 + len(daily) * 50
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="{height}" viewBox="0 0 1100 {height}">',
        '<rect width="100%" height="100%" fill="#102336"/>',
        '<g font-family="Arial, sans-serif" fill="#FAFCFF" font-size="18">',
    ]

    def label(left, y, text, size=18, color="#FAFCFF"):
        svg.append(
            f'<text x="{left}" y="{y}" font-size="{size}" fill="{color}">{escape(text)}</text>'
        )

    label(
        28,
        40,
        f"{plan}  ·  Weighted {model} tokens per 1% of the {meter.replace('_', '-')} limit",
        28,
    )
    label(
        28,
        73,
        "Date (GMT)       Window      Bars start at zero. White lines show 95% intervals when estimable.",
        18,
        "#C2D2E2",
    )
    previous = None
    for i, (day, window, value, ci) in enumerate(daily):
        y = 111 + 50 * i
        if previous and previous != window:
            svg.append(f'<path d="M28 {y - 25} H1070" stroke="#73DFD5"/>')
        previous = window
        label(28, y + 6, day)
        label(185, y + 6, str(window), 18, "#73DFD5")
        if value:
            svg.append(f'<path d="M250 {y} H{x(value):.1f}" stroke="#237C87" stroke-width="32"/>')
            if ci:
                left, right = map(x, ci)
                svg.append(
                    f'<path d="M{left} {y} H{right} M{left} {y - 8} v16 M{right} {y - 8} v16" stroke="white" stroke-width="3"/>'
                )
            svg.append(f'<circle cx="{x(value)}" cy="{y}" r="6" fill="white"/>')
        label(903, y + 7, number(value), 21)
    label(
        28,
        height - 23,
        "A change of window marks a reset. Partial days and thin samples can be noisy.",
        17,
        "#C2D2E2",
    )
    return "\n".join(svg + ["</g></svg>"])
