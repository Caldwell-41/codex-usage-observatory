"""The only network path. Publish one already-reviewed JSON blob through GitHub."""

import base64
import json
import subprocess
import time
from hashlib import sha1, sha256

from .data import (
    MAX_BYTES,
    NOTICE,
    check_addition,
    dates,
    encode,
    path_for,
    PATH,
    participant,
    require,
    review,
    stamp,
    validate,
)

UPSTREAM = "Caldwell-41/codex-usage-observatory"


def api(path, data=None, *, missing=False):
    cmd = ["gh", "api", "--hostname", "github.com", path]
    if data is not None:
        cmd += ["--method", "POST", "--input", "-"]
    if "/contents/" in path and data is not None:
        cmd[cmd.index("POST")] = "PUT"
    result = subprocess.run(
        cmd,
        input=json.dumps(data) if data is not None else None,
        text=True,
        capture_output=True,
        check=False,
        timeout=60,
    )
    if result.returncode:
        if missing and "HTTP 404" in result.stderr:
            return None
        raise ValueError(
            "GitHub request failed. Check gh auth status, permissions, existing files and open PRs."
        )
    return json.loads(result.stdout)


def blob_id(doc):
    """Compare the canonical file to its Git blob ID, including Git's object header."""
    raw = encode(doc)
    return sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()


def check_pending(request, number, doc):
    proposed = set(dates(doc))
    page = 1
    while True:
        pulls = request(f"repos/{UPSTREAM}/pulls?state=open&base=main&per_page=100&page={page}")
        for pr in pulls:
            if pr["user"]["id"] != number:
                continue
            # A valid data PR contains exactly one file.
            files = request(f"repos/{UPSTREAM}/pulls/{pr['number']}/files?per_page=2")
            if len(files) != 1 or not PATH.fullmatch(files[0]["filename"]):
                continue
            blob = request(f"repos/{UPSTREAM}/git/blobs/{files[0]['sha']}")
            require(blob["size"] <= MAX_BYTES, "Check the pending submission before publishing.")
            pending = validate(base64.b64decode(blob["content"]))
            require(proposed.isdisjoint(dates(pending)),
                    f"Dates overlap open PR #{pr['number']}. Nothing uploaded.")
        if len(pulls) < 100:
            return
        page += 1


def pr_title(login, doc):
    days = dates(doc)
    first, last = days[0], days[-1]
    if first == last:
        return f"{login}: Codex usage on {stamp(first, year=True)}"
    start = stamp(first, year=first.year != last.year)
    return f"{login}: Codex usage from {start} to {stamp(last, year=True)}"


def publish(raw, existing, login, request=api):
    doc = validate(raw)
    require(doc["schema"] == 4, "Use prepare again with a current client before publishing.")
    require(login, "Pin the intended public GitHub account with --account LOGIN.")
    account = request("user")
    user, number = account["login"], account["id"]
    require(
        user.casefold() == login.casefold(),
        f"GitHub is signed in as {user}. This differs from --account. Nothing uploaded.",
    )
    path = path_for(doc, number)
    check_addition(path, raw, number, existing)
    # A prior file may start on a different date and still cover the proposed days.
    # Check the upstream snapshot before creating a fork or exposing the payload.
    main = request(f"repos/{UPSTREAM}/git/ref/heads/main")["object"]["sha"]
    tree = request(f"repos/{UPSTREAM}/git/trees/{main}?recursive=1")
    require(tree.get("truncated") is False, "Incomplete GitHub history. Nothing uploaded.")
    who = participant(number)
    known = {
        path_for(d, number): blob_id(d)
        for (_, person, _), d in existing.items() if person == who
    }
    for entry in tree["tree"]:
        match = PATH.fullmatch(entry["path"])
        if match and match[2] == who:
            require(
                entry["path"] in known and known[entry["path"]] == entry["sha"],
                "GitHub has other submissions for this account. Refresh and prepare again.",
            )
    check_pending(request, number, doc)
    print(f"Publishing as {user} (id {number}) to {path} under CC0 1.0.", flush=True)
    repo = f"{user}/{UPSTREAM.split('/')[1]}"
    prefix = f"repos/{repo}"
    if repo.lower() != UPSTREAM.lower():
        fork = request(prefix, missing=True)
        if not fork:
            request(f"repos/{UPSTREAM}/forks", {"default_branch_only": True})
            for _ in range(10):
                fork = request(prefix, missing=True)
                if fork:
                    break
                time.sleep(2)
        require(
            fork and fork.get("parent", {}).get("full_name", "").lower() == UPSTREAM.lower(),
            "Expected a fork of this project. Check the fork before retrying.",
        )
    # A stable name also prevents duplicate open submissions on a retry.
    branch = f"usage-{doc['start']}"
    request(prefix + "/git/refs", {"ref": "refs/heads/" + branch, "sha": main})
    identity = {"name": user, "email": f"{number}+{user}@users.noreply.github.com"}
    request(
        f"{prefix}/contents/{path}",
        {
            "message": f"Add Codex usage from {doc['start']}",
            "branch": branch,
            "author": identity,
            "committer": identity,
            "content": base64.b64encode(raw).decode("ascii"),
        },
    )
    print(f"Published one data file on {repo} branch {branch}.")
    pr = request(
        f"repos/{UPSTREAM}/pulls",
        {
            "title": pr_title(user, doc),
            "head": user + ":" + branch,
            "base": "main",
            "body": "I reviewed the daily aggregates, confirm device coverage and confirm standard "
            "speed for any calls without a recorded tier. I have the right to share these "
            "aggregates and dedicate them under CC0 1.0. Please review Verify before merging.",
        },
    )
    return pr["html_url"]


def submit(path, existing, publish_now, coverage, login=None, accept_cc0=False, expected_sha=None):
    if publish_now:
        require(
            expected_sha,
            "Preview the file with submit FILE, then provide its --sha256 value to publish.",
        )
    require(path.is_file() and not path.is_symlink(), "Expected a regular prepared file")
    with path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    checksum = sha256(raw).hexdigest()
    if expected_sha is not None:
        require(
            expected_sha.lower() == checksum,
            "File differs from the reviewed SHA-256. Preview it again before sharing.",
        )
    doc = validate(raw)
    print(review(doc, existing))
    print(NOTICE)
    print(raw.decode())
    print(f"Preview SHA-256: {checksum}")
    if not publish_now:
        if login:
            print(f"Intended public account: {login} (checked only at publication).")
        print("Preview only. No GitHub requests made.")
        return
    require(
        coverage,
        "Confirm device coverage and any unrecorded speeds with --confirm-coverage.",
    )
    require(
        accept_cc0, "Review DATA-LICENSE and use --accept-cc0 to share aggregates under CC0 1.0."
    )
    print(publish(raw, existing, login))
