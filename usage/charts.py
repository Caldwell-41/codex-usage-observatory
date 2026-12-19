"""Static, accessible community charts. No personal-report or log inputs."""

from datetime import date, timedelta
from math import ceil, floor, log10
from statistics import fmean
from textwrap import wrap
from xml.sax.saxutils import escape

from .community import MIN_PAIRS
from .data import DAYS
from .models import MODELS
from .stats import group

WEEKS = 9
ROW_HEIGHT = 168
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
PLANS = {
    "prolite": "Pro Lite",
    "plus": "Plus",
    "pro": "Pro",
    "pro_100": "Pro $100",
    "pro_200": "Pro $200",
    "pro_500": "Pro $500",
    "pro_5x": "Pro 5×",
    "pro_20x": "Pro 20×",
}
# Stable colours even when a model is absent.
LIGHT = ("#075eb9", "#5654b5", "#ae4303", "#9c3866", "#007565", "#6642aa", "#914e15", "#356d17")
DARK = ("#78b7ff", "#aca6ff", "#ffa560", "#ff9cbd", "#5cdbbe", "#d4a5ff", "#ffbe7a", "#abe280")


def model_name(model):
    fields = model.split("-", 2)
    if len(fields) == 3 and fields[0] == "gpt":
        return f"{fields[2].title()} {fields[1]}"
    return model


def scope_name(plan, meter):
    limit = "weekly" if meter == "weekly" else "five-hour"
    return f"{PLANS.get(plan, plan)} · {limit} limit"


def stamp(day, year=False):
    return f"{day.day} {MONTHS[day.month - 1]}" + (f" {day.year}" if year else "")


def tokens(n):
    for scale, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "k"), (1, "")):
        if n >= 0.9995 * scale or not suffix:
            value = n / scale
            if value and value < 0.01:
                return f"{value:.2g}"
            places = 0 if value >= 100 else (1 if value >= 10 else 2)
            text = f"{value:.{places}f}"
            return (text.rstrip("0").rstrip(".") if places else text) + suffix


def dollars(n):
    if n >= 1e5:
        return "$" + tokens(n)
    return f"${n:,.2f}" if n >= 0.01 else f"${n:.3g}"


def percent(n):
    if abs(n) >= 10000:
        return ("+" if n > 0 else "−") + tokens(abs(n)) + "%"
    return f"{n:+.1f}%".replace("-0.0%", "0.0%").replace("+0.0%", "0.0%")


def tick_size(value):
    unit = 10 ** floor(log10(value))
    return next(k * unit for k in (1, 2, 2.5, 5, 10) if k * unit >= value)


class Figure:
    def __init__(self, dark, narrow):
        self.narrow = narrow
        self.width, self.left, self.right = (440, 154, 405) if narrow else (880, 226, 835)
        self.bg, self.ink, self.muted, self.grid = (
            ("#0d1117", "#edf2f7", "#aebccc", "#303a46")
            if dark
            else ("#ffffff", "#172430", "#505f70", "#dce3ea")
        )
        palette = DARK if dark else LIGHT
        self.colors = {m: palette[i % len(palette)] for i, m in enumerate(MODELS)}
        self.parts = []

    def text(self, x, y, text, size=15, color=None, weight=400, anchor="start"):
        if self.narrow:
            size = min(20, max(12, round(size * 0.8)))
        self.parts.append(
            f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{weight}" fill="{color or self.muted}">{escape(str(text))}</text>'
        )

    def caption(self, y, text):
        for i, line in enumerate(wrap(text, 56 if self.narrow else 105)):
            self.text(20, y + i * 19, line)
        return y + i * 19

    def x(self, i, count):
        return self.left + (self.right - self.left) * (i / (count - 1) if count > 1 else 0.5)

    def line(self, x, y, x2, y2, color=None, width=1, dashed=False, opacity=1):
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        self.parts.append(
            f'<line x1="{x:.1f}" x2="{x2:.1f}" y1="{y:.1f}" y2="{y2:.1f}" '
            f'stroke="{color or self.grid}" stroke-width="{width}" opacity="{opacity}"{dash}/>'
        )

    def dot(self, x, y, color, radius=5):
        self.parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" fill="{color}" '
            f'stroke="{self.bg}" stroke-width="1.5"/>'
        )

    def finish(self, height, title, description):
        return "\n".join(
            [
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {height}" '
                f'width="{self.width}" height="{height}" role="img" aria-labelledby="title desc">',
                f'<title id="title">{escape(title)}</title>',
                f'<desc id="desc">{escape(description)}</desc>',
                f'<rect width="100%" height="100%" fill="{self.bg}"/>',
                '<g font-family="system-ui, -apple-system, Segoe UI, sans-serif" '
                'style="font-variant-numeric:tabular-nums">',
                *self.parts,
                "</g>",
                "</svg>",
                "",
            ]
        )


def waiting(dark, narrow=False):
    fig = Figure(dark, narrow)
    title = "Waiting for the first qualifying week"
    detail = f"A weekly average needs {MIN_PAIRS} people using the same model, plan and limit in one GMT week."
    fig.text(20, 34, title, 24, fig.ink, 650)
    y = fig.caption(62, detail)
    y = fig.caption(
        y + 23, "Each person needs 20 percentage points of usage across at least two days."
    )
    return fig.finish(y + 22, title, detail)


def _trend(fig, top, model, dates, records):
    """Plot only observed weeks with enough people. A missing week breaks the line."""
    by_date = {date.fromisoformat(r["week"]): r for r in records}
    latest = max(by_date)
    current = by_date[latest]
    color = fig.colors[model]
    average = fmean(r["mean"] for r in records)
    low = min(r["mean_ci"][0] for r in records)
    high = max(r["mean_ci"][1] for r in records)
    # Leave headroom for the interval and avoid magnifying a nearly flat series.
    scale = tick_size(max((high - low) / 3, average * 0.045))
    bottom = max(0, floor(low / scale - 0.12))
    ceiling = max(ceil(high / scale + 0.12), bottom + 2)
    start = bottom * scale
    end = ceiling * scale

    def y(v):
        return top + ROW_HEIGHT - 20 - (v - start) / (end - start) * (ROW_HEIGHT - 40)

    fig.line(20, top, fig.width - 20, top)
    fig.text(20, top + 22, model_name(model), 19, color, 680)
    fig.text(20, top + 48, tokens(current["mean"]), 26, fig.ink, 690)
    fig.text(20, top + 67, f"Median {tokens(current['median'])}", 14)
    fig.text(20, top + 85, stamp(latest, True), 14)
    fig.text(20, top + 103, f"{current['n']} people", 14)
    # Keep the headline token rate and API value on exactly the same cohort.
    if current["priced"] == current["n"]:
        fig.text(20, top + 120, f"API {dollars(current['api_mean'])}", 14)
    if len(records) > 1:
        fig.text(20, top + 139, f"{len(records)}-week mean", 14)
        fig.text(20, top + 157, tokens(average), 16, fig.ink, 550)
    for i in range(bottom, ceiling + 1):
        value = i * scale
        fig.line(fig.left, y(value), fig.right, y(value))
        fig.text(fig.left - 12, y(value) + 5, tokens(value), 14, anchor="end")
    if len(records) > 1:
        fig.line(fig.left, y(average), fig.right, y(average), fig.muted, 1.5, True)

    previous = None
    for i, day in enumerate(dates):
        row = by_date.get(day)
        if row is None:
            previous = None
            continue
        x = fig.x(i, len(dates))
        pos = y(row["mean"])
        lo, hi = row["mean_ci"]
        fig.line(x, y(lo), x, y(hi), color, 5, opacity=0.38)
        if previous:
            fig.line(*previous, x, pos, color, 2.6)
        fig.dot(x, pos, color, 6 if day == latest else 4.5)
        previous = x, pos


def _pairs(fig, top, pairs, week):
    fig.line(20, top, fig.width - 20, top)
    if not pairs:
        fig.text(20, top + 34, "API value per 1%", 21, fig.ink, 650)
        return (
            fig.caption(
                top + 61,
                f"No two models had {MIN_PAIRS} people with API estimates for both in the week of {stamp(week)}.",
            )
            + 22
        )
    # The full report covers all pairs. Feature one reference to keep the graphic legible.
    ref = pairs[0]["reference"]
    rows = [p for p in pairs if p["reference"] == ref]
    fig.text(20, top + 35, f"How does API value compare with {model_name(ref)}?", 23, fig.ink, 680)
    end_label = fig.caption(
        top + 63,
        f"Median difference in Standard API value per 1% for people using both models the week of {stamp(week, True)}.",
    )
    top = end_label - 63
    edge = max(5, max(abs(v) for row in rows for v in row["ci"]))
    limit = tick_size(edge * 0.6)
    # Leave space for the equality label even when a large positive ratio sets the scale.
    a, b = -max(limit / 2, min(limit * 2, 100)), limit * 2

    def x(v):
        left, span = (126, 166) if fig.narrow else (fig.left, 445)
        return left + (v - a) / (b - a) * span

    ticks = [0, limit]
    if x(0) - x(-min(limit, 80)) > (36 if fig.narrow else 68):
        ticks.insert(0, -min(limit, 80))
    end = top + 119 + len(rows) * 62
    for tick in ticks:
        fig.text(x(tick), top + 99, "Equal" if not tick else percent(tick), 14, anchor="middle")
        fig.line(
            x(tick), top + 110, x(tick), end, fig.grid if tick else fig.muted, dashed=tick == 0
        )
    for j, row in enumerate(rows):
        pos = top + 139 + j * 62
        color = fig.colors[row["model"]]
        fig.text(20, pos, model_name(row["model"]), 18, color, 650)
        fig.text(20, pos + 20, f"{row['paired']} people", 14)
        lo, hi = row["ci"]
        fig.line(x(lo), pos, x(hi), pos, color, 3)
        fig.dot(x(row["change"]), pos, color, 6)
        fig.text(fig.width - 20, pos, percent(row["change"]), 19, fig.ink, 680, "end")
        fig.text(fig.width - 20, pos + 20, f"{percent(lo)} to {percent(hi)}", 14, anchor="end")
    note = (
        "All 95% intervals include zero. The differences in API value are uncertain."
        if all(r["ci"][0] <= 0 <= r["ci"][1] for r in rows)
        else "Positive differences mean more API value per 1%. See the report for the adjusted tests."
    )
    return fig.caption(end + 26, note) + 21


def render(plan, meter, rows, pairs, last, dark=False, narrow=False):
    """Draw a single plan and meter, using a shared calendar across its models."""
    fig = Figure(dark, narrow)
    first = max(last - (WEEKS - 1) * DAYS, min(date.fromisoformat(r["week"]) for r in rows))
    dates = [first + i * DAYS for i in range((last - first).days // 7 + 1)]
    by_model = group(rows, lambda r: r["model"])
    title = scope_name(plan, meter)
    fig.text(20, 30, title, 17, fig.ink, 650)
    fig.text(
        fig.width - 20, 30, f"Through {stamp(last + timedelta(days=6), True)} GMT", 16, anchor="end"
    )
    fig.text(20, 72, "Average weighted tokens per 1%", 29, fig.ink, 690)
    explanation = "Each row has its own scale and latest qualifying date."
    if any(len(items) > 1 for items in by_model.values()):
        explanation += " Dashed lines show the mean across weeks."
    top = fig.caption(101, explanation) + 21
    for model in MODELS:
        if model in by_model:
            _trend(fig, top, model, dates, by_model[model])
            top += ROW_HEIGHT
    fig.text(20, top + 17, "Week starting", 14)
    labels = set(range(len(dates)))
    if narrow and len(dates) > 5:
        labels = {0, (len(dates) - 1) // 2, len(dates) - 1}
    for i in sorted(labels):
        fig.text(fig.x(i, len(dates)), top + 17, stamp(dates[i]), 14, anchor="middle")
    note = (
        "Each dot is a weekly mean. Each person counts once. Bars show approximate 95% intervals."
    )
    if any(len(items) < len(dates) for items in by_model.values()):
        note += f" Gaps mean fewer than {MIN_PAIRS} people."
    if any(r["n"] == r["priced"] for r in rows):
        note += " API values use the same fixed Standard prices."
    y = fig.caption(top + 51, note)
    height = _pairs(fig, y + 23, pairs, last)
    description = (
        f"Mean weighted tokens per 1% from {stamp(first, True)} to {stamp(last, True)}, GMT. "
        "See the accompanying table for model values and account counts."
    )
    return fig.finish(height, title, description)
