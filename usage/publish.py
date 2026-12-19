"""The only network path. Publish one already-reviewed JSON blob through GitHub."""

import base64
import json
import subprocess
import time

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
from .models import V1_MODEL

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


def publish(raw, existing, request=api):
    doc = validate(raw)
    account = request("user")
    user, number = account["login"], account["id"]
    path = path_for(doc, number)
    check_addition(path, raw, number, existing)
    paths = [path]
    if doc["model"] == V1_MODEL:
        # An older client or stale checkout may not have seen the other schema yet.
        paths.append(public_path(doc["week"], number, V1_MODEL, 3 - doc["schema"]))
    for candidate in paths:
        if request(f"repos/{UPSTREAM}/contents/{candidate}", missing=True) is not None:
            raise ValueError("This model and week already exist upstream.")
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
    branch = f"usage-{doc['model']}-{doc['week']}"
    main = request(f"repos/{UPSTREAM}/git/ref/heads/main")["object"]["sha"]
    request(prefix + "/git/refs", {"ref": "refs/heads/" + branch, "sha": main})
    title = f"Add {doc['model']} usage for week of {doc['week']}"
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
            "body": "I reviewed the aggregate measurements and confirm standard speed and device coverage. "
            "Please review the validation results and any coverage limitations before merging.",
        },
    )
    return pr["html_url"]


def submit(path, existing, publish_now, coverage):
    require(path.is_file() and not path.is_symlink(), "Expected a regular prepared file")
    with path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    doc = validate(raw)
    print(review(doc, existing))
    print(NOTICE)
    print(raw.decode())
    if not publish_now:
        print("Preview only. No GitHub requests made.")
        return
    require(
        coverage,
        "Confirm all devices and standard speed with --confirm-coverage before publishing.",
    )
    print(publish(raw, existing))
