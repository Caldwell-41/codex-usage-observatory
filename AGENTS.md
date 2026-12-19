# Codex Usage Observatory

## Private analysis

1. Follow the [README](README.md). Default to `python3 observatory.py analyse --days 21` (GPT-6.3 Astra). Honour requested dates. Use `--model all` or one exact registered ID consistently across exports, analysis and preparation. Never relabel unsupported models.
2. Check CLI diagnostics for missing coverage, unsupported activity and unrecorded speed. Include all devices for one account only. Keep exports and personal reports, charts and posts outside the checkout. Never share raw sessions.
3. Give the report path. Summarise each model, plan and meter in GMT with raw and weighted tokens per point, intervals, points used, mixed activity, exclusions and evidence gaps. Stop unless asked to contribute.

## Public contribution

1. Read [privacy](README.md#privacy-at-a-glance) and [submission steps](README.md#contribute-one-week). Confirm models. Each account can contribute each completed GMT date once. Explain public GitHub identity, links across dates and models, exposure before PR creation and persistent copies.
2. Use an up-to-date checkout and check for pending submissions. For an authorised contribution, get the numeric ID with `gh api --hostname github.com user --jq .id`. Run `prepare --github-id NUMBER` with matching devices and models. Default to the last 21 completed GMT days. Skip accepted dates and stop if nothing is new. Do not upload overlapping pending dates. Preview offline with `python3 observatory.py submit FILE`. Show the full JSON, warnings and SHA-256. Stop if coverage or speed is uncertain.
3. For authorised submissions, show the login returned by `gh api --hostname github.com user --jq .login`. Confirm release rights and explain unrestricted CC0 reuse. Wait for explicit approval of the file, login, device coverage, Standard speed for unrecorded calls and CC0 release.
4. Publish with the approved checksum. If file, checksum, login or scope changes, preview again and renew consent.

   `python3 observatory.py submit FILE --account LOGIN --sha256 PREVIEW_SHA256 --publish --confirm-coverage --accept-cc0`

   Return the PR link. Only the owner merges. If PR creation fails after upload, check the public branch and PRs before retrying.

## Maintenance

- Review data separately with the [base validator](METHODS.md#maintainer-review). Interpret trends using [METHODS](METHODS.md). Change each [rule](METHODS.md#where-rules-live) at its source. Test both sides of each boundary in every caller with synthetic data. Reproduce bugs in regression tests.
- Require explicit owner approval to weaken safeguards, tests or thresholds. Version public field, measurement and signal changes. Document compatibility.
- Run `python3 -m unittest discover -s tests -v` and `python3 observatory.py community --stdout`. Verify collection and preview stay offline. For [gallery changes](METHODS.md#publishing-community-charts), run `python3 observatory.py charts --check`. Record results and gaps in the [PR](.github/pull_request_template.md).
