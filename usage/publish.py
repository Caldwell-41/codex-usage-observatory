"""The only network path. Publish one already-reviewed JSON blob through GitHub."""

import base64
import json
import subprocess
import time
from hashlib import sha256

from .data import (
    MAX_BYTES,
    NOTICE,
    check_addition,
    path_for,
    public_path,
    require,
    review,
    validate,
)
from .models import V2_MODELS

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


def publish(raw, existing, login, request=api):
    doc = validate(raw)
    require(doc["schema"] == 3, "Use prepare again with a current client before publishing.")
    require(login, "Pin the intended public GitHub account with --account LOGIN.")
    account = request("user")
    user, number = account["login"], account["id"]
    require(
        user.casefold() == login.casefold(),
        f"GitHub is signed in as {user}. This differs from --account. Nothing uploaded.",
    )
    path = path_for(doc, number)
    check_addition(path, raw, number, existing)
    # v1 and v3 share a filename. Also check both paths a v2 client could use.
    paths = [path] + [public_path(doc["week"], number, m, 2) for m in V2_MODELS]
    for candidate in paths:
        if request(f"repos/{UPSTREAM}/contents/{candidate}", missing=True) is not None:
            raise ValueError("Measurements for this week already exist upstream.")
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
    branch = f"usage-{doc['week']}"
    main = request(f"repos/{UPSTREAM}/git/ref/heads/main")["object"]["sha"]
    request(prefix + "/git/refs", {"ref": "refs/heads/" + branch, "sha": main})
    title = f"Add Codex usage for week of {doc['week']}"
    identity = {"name": user, "email": f"{number}+{user}@users.noreply.github.com"}
    request(
        f"{prefix}/contents/{path}",
        {
            "message": title,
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
            "title": title,
            "head": user + ":" + branch,
            "base": "main",
            "body": "I reviewed the weekly aggregates, confirm device coverage and confirm standard "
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
