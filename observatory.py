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
    DAYS,
    MAX_BYTES,
    MAX_SPANS,
    NOTICE,
    TOO_LARGE,
    conflicts,
    digest,
    encode,
    history,
    key_for,
    latest_week,
    monday,
    packet,
    participant,
    read_file,
    require,
    review,
    status,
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
        ("prepare", "Preview one completed week for review before sharing"),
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
                default=latest_week(),
                help="Monday in GMT, YYYY-MM-DD",
            )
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
        "charts", help="Build charts from eligible public v3 submissions or the worked example"
    )
    cmd.add_argument("--check", action="store_true", help="Check the gallery without writing files")
    cmd = commands.add_parser(
        "community", help="Compare accepted measurements by plan and calendar week"
    )
    cmd.add_argument("--stdout", action="store_true", help="Print only")
    cmd.add_argument("--json", action="store_true", help="Print aggregate JSON and write no files")
    cmd.add_argument("--out", type=Path, default=PRIVATE)
    cmd.add_argument(
        "--personal",
        type=Path,
        help="Also include private completed weeks from this analysis directory",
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


def community(args):
    docs = history(ROOT)
    if args.personal:
        require(
            args.github_id, "Supply --github-id so an accepted personal week is counted only once."
        )
        who = participant(args.github_id)
        for path in sorted(args.personal.glob("week-*.json")):
            doc = read_file(path)
            key = key_for(doc, who)
            if conflicts(docs, key):
                continue
            marker = digest(doc)
            require(
                all(marker != digest(prev) for prev in docs.values()), "Duplicate personal data"
            )
            docs[key] = doc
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


def local(args):
    now = datetime.now(timezone.utc)
    if args.command == "prepare":
        require(
            args.week.weekday() == 0 and args.week <= latest_week(),
            "Use a completed GMT week starting Monday.",
        )
        start, end = timestamp(str(args.week)), timestamp(str(args.week + DAYS))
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
        raw = encode(packet(rows, args.week))
        doc = validate(raw)
        print(review(doc, history(ROOT)))
        print(NOTICE)
        print(raw.decode())
        print("Verify dates, plan, totals, device coverage, exclusions and speed before sharing.")
        dest = save_candidate(out / f"candidate-{args.model}-{args.week}.json", raw)
        print("Local only.", dest)
        return
    body, charts = personal(rows, issues, start, end, args.model)
    body += REPORT_FOOTER
    dest = out / now.strftime("report-%Y%m%dT%H%M%S-%fZ")
    dest.mkdir(mode=0o700)
    (dest / "report.md").write_text(body, encoding="utf-8")
    for name, svg in charts.items():
        (dest / (name + ".svg")).write_text(svg, encoding="utf-8")
    week = monday(datetime.fromtimestamp(start, timezone.utc).date())
    if timestamp(str(week)) < start:
        week += DAYS
    while timestamp(str(week + DAYS)) <= end:
        if any(
            status(r) and r.calls and r.points and str(week) <= r.day < str(week + DAYS)
            for r in rows
        ):
            doc = packet(rows, week)
            raw = encode(doc)
            if len(raw) > MAX_BYTES or len(doc["spans"]) > MAX_SPANS:
                print(f"Skipped weekly JSON for {week}. {TOO_LARGE}")
            else:
                validate(raw)
                (dest / f"week-{week}-{args.model}.json").write_bytes(raw)
        week += DAYS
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
