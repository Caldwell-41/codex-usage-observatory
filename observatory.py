#!/usr/bin/env python3
"""Local usage analysis with a separate, explicit submission step."""

import argparse
import json
import os
import subprocess
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path

from usage import REPORT_FOOTER
from usage.collect import collect, save_private, stamp, timestamp
from usage.community import report, summary
from usage.data import (
    DAY,
    WEEK,
    MAX_DAYS,
    MAX_BYTES,
    MAX_SPANS,
    NOTICE,
    TOO_LARGE,
    conflicts,
    covered,
    dates,
    digest,
    encode,
    history,
    key_for,
    observed_models,
    packet,
    participant,
    read_file,
    require,
    review,
    status,
    unique_windows,
    validate,
)
from usage.gallery import public_charts
from usage.meter import measure
from usage.models import ALL, DEFAULT_MODEL, MODELS
from usage.publish import submit
from usage.report import personal

ROOT = Path(__file__).resolve().parent
PRIVATE = Path.home() / ".codex-usage-observatory"


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    for name, help_text in [
        ("analyse", "Make a private personal report and charts"),
        ("export", "Save private device measurements for a multi-device analysis"),
        ("prepare", "Prepare up to 21 completed GMT days for review"),
    ]:
        cmd = commands.add_parser(name, help=help_text)
        cmd.add_argument(
            "--model",
            choices=[ALL, *sorted(MODELS)],
            default=DEFAULT_MODEL,
            help=f"One exact log model ID (default {DEFAULT_MODEL}) or all registered models",
        )
        cmd.add_argument(
            "--home",
            action="append",
            type=Path,
            help="Codex home directory, repeat for multiple computers",
        )
        cmd.add_argument(
            "--include",
            action="append",
            default=[],
            type=Path,
            help="Add a private export from another computer",
        )
        cmd.add_argument("--only-imports", action="store_true", help="Skip local sessions")
        cmd.add_argument(
            "--out",
            type=Path,
            default=PRIVATE,
            help="Private destination directory outside this repository",
        )
        if name == "prepare":
            cmd.add_argument(
                "--week",
                type=date.fromisoformat,
                help="Compatibility shortcut for seven days starting on this GMT date",
            )
            cmd.add_argument("--days", type=int, help="Completed GMT days (default 21, maximum 21)")
            cmd.add_argument("--end", type=date.fromisoformat, help="Exclusive GMT date (default today)")
            cmd.add_argument("--github-id", help="Numeric GitHub ID to skip dates in local history")
        else:
            cmd.add_argument("--days", type=int, default=21)
            cmd.add_argument(
                "--start", help="Inclusive ISO date or time, GMT unless offset supplied"
            )
            cmd.add_argument("--end", help="Exclusive ISO date or time, default now")
    cmd = commands.add_parser("submit", help="Preview by default. Publish only with explicit flags")
    cmd.add_argument("file", type=Path)
    cmd.add_argument(
        "--publish", action="store_true", help="Publish this file in a public GitHub PR"
    )
    cmd.add_argument(
        "--confirm-coverage",
        action="store_true",
        help="I checked all devices and confirmed standard speed wherever the tier is missing",
    )
    cmd.add_argument("--account", help="GitHub login to verify before uploading")
    cmd.add_argument(
        "--sha256", help="Required for --publish. Use the SHA-256 from the offline preview."
    )
    cmd.add_argument(
        "--accept-cc0",
        action="store_true",
        help="I have the right to share the reviewed aggregates and dedicate them under CC0 1.0",
    )
    cmd = commands.add_parser("validate", help="Check a prepared JSON file locally")
    cmd.add_argument("file", type=Path)
    cmd = commands.add_parser(
        "charts", help="Build charts from eligible public submissions or the worked example"
    )
    cmd.add_argument("--check", action="store_true", help="Check the gallery without writing files")
    cmd = commands.add_parser(
        "community", help="Compare accepted measurements by plan and rolling seven-day window"
    )
    cmd.add_argument("--stdout", action="store_true", help="Print only")
    cmd.add_argument("--json", action="store_true", help="Print aggregate JSON and write no files")
    cmd.add_argument("--out", type=Path, default=PRIVATE)
    cmd.add_argument(
        "--personal",
        type=Path,
        help="Also include private completed days from this analysis directory",
    )
    cmd.add_argument(
        "--github-id",
        type=int,
        help="Your numeric GitHub ID for duplicate prevention with --personal",
    )
    return cli


def directory(target):
    target = target.expanduser().resolve()
    require(
        target != ROOT and ROOT not in target.parents,
        "Write private results outside the repository.",
    )
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    return target


def retain_dates(doc, remaining):
    """Accepted days take precedence over overlapping private report dates."""
    first = date.fromisoformat(doc["start"])
    shift = (remaining[0] - first).days
    offsets = [(d - first).days for d in remaining]
    return dict(
        doc,
        private_models=observed_models(doc),
        start=str(remaining[0]),
        days=[i - shift for i in offsets],
        spans=[dict(r, day=r["day"] - shift) for r in doc["spans"] if r["day"] in offsets],
    )


def community(args):
    docs = history(ROOT)
    if args.personal:
        require(
            args.github_id, "Supply --github-id so an accepted date is counted only once."
        )
        who = participant(args.github_id)
        for path in sorted(args.personal.glob("week-*.json")):
            doc = read_file(path)
            if conflicts(docs, doc, who):
                if doc["schema"] != 4:
                    continue
                remaining = sorted(set(dates(doc)) - covered(docs, who))
                if not remaining:
                    continue
                doc = retain_dates(doc, remaining)
            key = key_for(doc, who)
            marker = digest(doc)
            require(
                all(marker != digest(prev) for prev in docs.values()), "Duplicate personal data"
            )
            docs[key] = doc
        unique_windows(docs)
    if args.json:
        output = summary(docs, private=bool(args.personal))
        print(json.dumps(output, allow_nan=False, indent=2, sort_keys=True))
        return
    output = report(docs, private=bool(args.personal)) + REPORT_FOOTER
    if args.stdout:
        print(output)
    else:
        path = directory(args.out) / "community.md"
        require(not path.is_symlink(), "Refusing to follow an output symlink.")
        path.write_text(output, encoding="utf-8")
        print(output)
        print("Saved", path)


def save_candidate(path, raw):
    """Never overwrite an earlier review or approval when the inputs change."""
    tag = sha256(raw).hexdigest()[:12]
    for dest in (path, path.with_name(f"{path.stem}-{tag}.json")):
        try:
            with dest.open("xb") as f:
                f.write(raw)
            return dest
        except FileExistsError:
            if (
                not dest.is_symlink()
                and dest.is_file()
                and dest.stat().st_size == len(raw)
                and dest.read_bytes() == raw
            ):
                return dest
    raise ValueError("These candidate names are in use. Set --out to a new private directory.")


def contribution_dates(args, today, existing):
    if args.week:
        require(args.days is None and args.end is None, "Use --week or --days and --end")
        end, count = args.week + WEEK, 7
    else:
        end = args.end or today
        count = args.days if args.days is not None else MAX_DAYS
    require(1 <= count <= MAX_DAYS and end <= today, "Choose 1–21 completed GMT days")
    require(args.github_id or not existing, "Provide --github-id NUMBER to skip accepted dates offline")
    taken = covered(existing, participant(args.github_id)) if args.github_id else set()
    requested = [end - DAY * i for i in range(count, 0, -1)]
    return [day for day in requested if day not in taken]


def local(args):
    now = datetime.now(timezone.utc)
    if args.command == "prepare":
        existing = history(ROOT)
        selected = contribution_dates(args, now.date(), existing)
        if not selected:
            print("All requested dates have already been submitted. Nothing to share.")
            return
        print("New GMT dates:", ", ".join(map(str, selected)))
        start, end = timestamp(str(selected[0])), timestamp(str(selected[-1] + DAY))
    else:
        end = timestamp(args.end) if args.end else now.timestamp()
        start = timestamp(args.start) if args.start else end - args.days * 86400
    require(
        0 < start < end <= now.timestamp() + 1, "Check start and end times. Use a completed period."
    )
    require(not (args.only_imports and args.home), "Use --include with --only-imports, not --home.")
    default_home = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))).expanduser()
    roots = [] if args.only_imports else args.home or [default_home]
    require(roots or args.include, "Add at least one source.")
    # Warm up integer balances across week boundaries and allow a closing buffer for other activity.
    read_start, read_end = start - 86400, min(now.timestamp(), end + 3600)
    events, issues = collect(
        roots, args.include, read_start, read_end, args.model, coverage=(start, end)
    )
    require(events, "No usage events found. Check the requested dates and Codex home.")
    out = directory(args.out)
    if args.command == "export":
        path = out / f"device-{args.model}-{int(start)}-{int(end)}.jsonl"
        save_private(path, events, issues, read_start, read_end, args.model)
        print("Private export, includes precise times. Do not publish.", path)
        return
    rows, counters = measure(events, start, end, args.model)
    issues.update(counters)
    print(
        f"{args.model} · {stamp(start)} to {stamp(end)} GMT. Devices and chat coverage must be checked separately."
    )
    print("Checks:", json.dumps(issues, sort_keys=True))
    if args.command == "prepare":
        offsets = [(d - selected[0]).days for d in selected]
        raw = encode(packet(rows, selected[0], offsets))
        doc = validate(raw)
        print(review(doc, existing))
        print(NOTICE)
        print(raw.decode())
        print("Verify dates, plan, totals, device coverage, exclusions and speed before sharing.")
        dest = save_candidate(out / f"candidate-{args.model}-{selected[0]}.json", raw)
        print("Local only.", dest)
        return
    body, charts = personal(rows, issues, start, end, args.model)
    body += REPORT_FOOTER
    dest = out / now.strftime("report-%Y%m%dT%H%M%S-%fZ")
    dest.mkdir(mode=0o700)
    (dest / "report.md").write_text(body, encoding="utf-8")
    for name, svg in charts.items():
        (dest / (name + ".svg")).write_text(svg, encoding="utf-8")
    first = datetime.fromtimestamp(start, timezone.utc).date()
    if timestamp(str(first)) < start:
        first += DAY
    stop = datetime.fromtimestamp(end, timezone.utc).date()
    while first < stop:
        limit = min(stop, first + MAX_DAYS * DAY)
        if any(status(r) and r.calls and r.points and str(first) <= r.day < str(limit) for r in rows):
            doc = packet(rows, first, range((limit - first).days))
            raw = encode(doc)
            if len(raw) > MAX_BYTES or len(doc["spans"]) > MAX_SPANS:
                print(f"Skipped private JSON for {first}. {TOO_LARGE}")
            else:
                validate(raw)
                (dest / f"week-{first}-{args.model}.json").write_bytes(raw)
        first = limit
    print(body)
    print("Private report", dest / "report.md")


def main():
    if os.name == "posix":
        os.umask(0o077)
    args = parser().parse_args()
    try:
        if args.command == "community":
            community(args)
        elif args.command == "charts":
            public_charts(ROOT, args.check)
            print(
                "Community charts verified." if args.check else "Community charts saved in media/."
            )
        elif args.command == "submit":
            submit(
                args.file,
                history(ROOT),
                args.publish,
                args.confirm_coverage,
                args.account,
                args.accept_cc0,
                args.sha256,
            )
        elif args.command == "validate":
            print(review(read_file(args.file), history(ROOT)))
        else:
            local(args)
    except (ValueError, OSError, subprocess.SubprocessError, OverflowError) as exc:
        raise SystemExit("Observatory: " + str(exc)) from None


if __name__ == "__main__":
    main()
