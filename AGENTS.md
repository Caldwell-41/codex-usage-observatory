# Codex Usage Observatory

## Private analysis

Read [README.md](README.md) for setup, extra computers, date selection and combining private and community results.

1. Use `python3 observatory.py analyse --days 21` unless the user specifies a period. Use `--model all` when requested, or one exact registered ID. The default is GPT-6.3 Astra. Use the same selection for each device export, analysis and candidate. For an unsupported model, explain the gap and never relabel it.
2. Check for missing devices, other accounts, unrecorded speed, unsupported activity and partial coverage. Include only devices from one account. Use the CLI diagnostics for model discovery. Keep reports and private exports outside the checkout. Never paste raw sessions into chat, GitHub or a public report.
3. Return the private report path and summarise each model, plan and meter in GMT. Give raw and weighted tokens per point, intervals, points used, mixed periods and exclusions. Report insufficient evidence where applicable. Stop here unless the user requested a contribution.

## Public contribution

1. Read [privacy](README.md#privacy-at-a-glance) and [submission steps](README.md#contribute-one-week). Confirm the selected models and completed GMT week. Explain the one-file limit, public GitHub identity, linkability across weeks and models, and persistence of public copies. If coverage or an unrecorded tier is uncertain, stop at the local preview.
2. Run `prepare` with the same devices and selection, then `python3 observatory.py submit FILE`. Keep the SHA-256 printed by this preview. Show the full candidate JSON, warnings and intended GitHub login. For an authorised GitHub submission, `gh api --hostname github.com user --jq .login` identifies the active account. Explain that CC0 permits anyone to reuse the submitted numbers. Confirm the contributor has the right to release them.
3. Wait for explicit approval of this file, public account, device coverage, Standard speed for unrecorded calls and CC0 release. If the file, account or scope changes, preview again. Run `python3 observatory.py submit FILE --account LOGIN --sha256 PREVIEW_SHA256 --publish --confirm-coverage --accept-cc0` only with that consent and the checksum from the approved preview. If the checksum differs, preview the new file and obtain fresh consent. Return the PR link. Leave merging to the owner. If opening the PR fails after upload, check the reported public branch and existing PRs before retrying.

## Maintenance

Read [METHODS.md](METHODS.md) before changing models, measurement rules or schema, reviewing submissions or interpreting trends. Use synthetic test data. Keep personal reports, charts and posts out of Git. Review data with the trusted base validator, separately from code changes.

Run `python3 -m unittest discover -s tests -v` and `python3 observatory.py community --stdout` after code changes. Verify local collection and preview stay offline. Version changes to public fields or measurement definitions and explain compatibility.
