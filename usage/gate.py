"""Run the main branch validator on untrusted data blobs without executing PR files."""

import os
import subprocess
from pathlib import Path

from .data import MAX_BYTES, check_addition, history, require, review


def git(*args):
    return subprocess.check_output(["git", *args])


def verify(base, head, author, root, run=git):
    delta = run("diff", "--no-renames", "--name-only", "-z", base, head, "--").split(b"\0")
    names = [n for n in delta if n]
    data = [n for n in names if n == b"submissions" or n.startswith(b"submissions/")]
    if not data:
        return "code"
    require(len(names) == 1, "A data PR must add exactly one file and change nothing else.")
    from .data import PATH

    path = data[0].decode("ascii")
    require(PATH.fullmatch(path), "Unexpected submission path")
    require(
        not run("ls-tree", base, "--", path),
        "Edits to accepted measurements require separate review",
    )
    entry = run("ls-tree", head, "--", path).split()
    require(entry[:2] == [b"100644", b"blob"], "Expected one non-executable regular file")
    oid = entry[2].decode("ascii")
    require(int(run("cat-file", "-s", oid)) <= MAX_BYTES, "Submission too large")
    existing = history(root)
    doc = check_addition(path, run("cat-file", "blob", oid), author, existing)
    print(review(doc, existing))
    return "data"


if __name__ == "__main__":
    try:
        kind = verify(
            os.environ["BASE"],
            os.environ["HEAD_COMMIT"],
            os.environ["AUTHOR_ID"],
            Path(__file__).resolve().parents[1],
        )
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            print("kind=" + kind, file=f)
    except (ValueError, TypeError, OverflowError):
        raise SystemExit(
            "Invalid submission. Use the generated file unchanged, check author, dates, "
            "duplicate records and coverage, and keep code in separate PRs."
        )
