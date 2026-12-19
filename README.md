# Codex Usage Observatory

**How many tokens does 1% of my Codex limit buy? Has that changed?**

**One point is 1% of a limit.** Codex logs how much of each limit you've used as a whole percentage (`used_percent`). If your weekly usage goes from 34% to 37%, you've used **3 percentage points**. If that work took 4.2 million weighted tokens, divide by 3 to get **1.4 million weighted tokens per 1%**.

Run a private report to see your raw and [weighted tokens](#read-the-results) per point, resets and uncertainty for each model and plan. Weekly and five-hour limits appear separately. You can also contribute a completed week to the community dataset.

This is an independent project. OpenAI's included subscription formula is unknown. The tool measures what happened on the accounts that took part.

<picture>
  <source media="(max-width: 580px) and (prefers-color-scheme: dark)" srcset="media/community-narrow-dark.svg">
  <source media="(max-width: 580px)" srcset="media/community-narrow-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="media/community-dark.svg">
  <img src="media/community-light.svg" alt="Weighted tokens per 1% of a Codex limit. Each weekly average needs at least 10 qualifying contributors.">
</picture>

[All charts and exact values](media/README.md) · [Compare models and weeks](#compare-models-and-weeks) · [Contribute a week](#contribute-one-week)

## Run a private report

Use Python 3.10 or newer. On Windows replace `python3` with `py -3`. Clone the project or [download the ZIP](https://github.com/Caldwell-41/codex-usage-observatory/archive/refs/heads/main.zip) and open a terminal in the extracted folder.

```sh
git clone https://github.com/Caldwell-41/codex-usage-observatory.git
cd codex-usage-observatory
python3 observatory.py analyse --model all --days 21
```

Open the printed `report.md` path. Reports and personal charts stay under `~/.codex-usage-observatory/` by default. The analysis runs offline. No GitHub account is needed.

**Prefer just one model?** Replace `all` with an exact ID on every command that reads logs. Omitting `--model` selects `gpt-6.3-astra`. For example, to look at Sol alone, run

```sh
python3 observatory.py analyse --model gpt-6.2-sol --days 21
```

| Family | Supported log IDs |
|---|---|
| Astra | `gpt-6.3-astra`, `gpt-6.2-astra`, `gpt-6-astra` |
| Sol | `gpt-6.2-sol`, `gpt-6.1-sol`, `gpt-6-sol` |
| Terra | `gpt-6.1-terra` |
| Luna | `gpt-6-luna` |

`all` scans each log once and keeps the models separate. Unknown model names stay out of exports. Use `--start YYYY-MM-DD --end YYYY-MM-DD` for a fixed period. Dates are GMT and the end is excluded.

### Read the results

**Why can I see more than 100 points?** We add up increases on each meter across resets. If you use 70 points of your weekly limit, then another 40 after it resets, the report counts 110 weekly points. The same work can move the five-hour meter too, so we never add the two meters together.

- **Raw tokens** count input and output once. A high proportion of cached input can make this number very large.
- **Weighted tokens** express work in units of uncached input for that model. For GPT-6.3 Astra, 20 cache reads count as one uncached input token and one output token counts as five. The [weighting assumptions](METHODS.md#what-1-means) vary by model. Long requests get no extra subscription multiplier.
- **Mixed activity** occurs when several models use the same account meter. For example, if Astra and Sol run together while the meter rises from 20% to 23%, we record three shared points. Neither model gets those points in its rate. The all-model candidate keeps both token totals. A single-model candidate omits the shared period. The file doesn’t say whether you selected one model or all of them.
- **Speed** comes from Codex settings when available. Fast and other nonstandard tiers stay out of Standard estimates. Missing speed is labelled `unrecorded` and provisionally treated as Standard.
- **Uncertainty** grows with sparse activity, whole-number readings and missing work. A missing interval or rate means there wasn't enough usable evidence.

If no data appears, check `CODEX_HOME` or pass `--home /path/to/.codex`. Python 3.14+ reads Zstandard archives directly. On older Python versions, install `zstandard` in a virtual environment for compressed sessions. Install `tzdata` there if working-hour comparisons are unavailable.

### If you use more than one computer

On each additional computer for the **same account**, export a period covering your report. Use the same model selection on all devices.

```sh
python3 observatory.py export --model all --days 30
```

Transfer that file privately to the main computer. Repeat `--include` for each extra device on both analysis and preparation. The tool merges the timelines and removes duplicate copies of the same call.

```sh
python3 observatory.py analyse --model all --days 21 --include "PATH_TO_DEVICE.jsonl"
python3 observatory.py prepare --model all --include "PATH_TO_DEVICE.jsonl"
```

Old single-model exports can only cover their original model. For `all`, export again from the original logs. If several accounts shared a log folder, another machine is missing, or ChatGPT or cloud activity also moved the meter, keep uncertain results private.

## Privacy at a glance

**A contribution is public and identifiable.** Sharing is optional. There is no collection server, telemetry or background uploader. The minimum sample size for a graph provides no anonymity. Even submissions too small for a graph are public once uploaded.

| Step | What happens |
|---|---|
| Analyse | Reads local Codex sessions, which can contain sensitive material. Uses usage and settings metadata. Saves private reports, charts and weekly summaries. |
| Export a device | Saves precise times, resets, model selection, tier, usage, warnings and hashed keys for matching duplicate calls. Keep this file private. |
| Prepare or preview | Displays the exact proposed JSON. Preparation also saves it locally. Neither command contacts GitHub. |
| Publish | Uploads the reviewed JSON to GitHub. The public fork or branch can expose it before the pull request opens. |

**The public JSON includes** the GMT week and active days, plan, meter, reset order, opening and closing percentages, activity classification, model IDs, recorded or missing speed, input size bands, call counts and totals for uncached input, cache reads, cache writes and output including reasoning. It also names the data terms. Selecting `all` can reveal which models you used together. Excluded periods can still appear in the file.

**It leaves out** prompts, replies, code, tool output, project names, paths, credentials, IP addresses, machine names, Codex account and session IDs, device keys, exact event times, private reports and charts. The collector doesn't query T3's database.

**Your GitHub identity is visible.** The PR shows your handle. The commit uses your handle and a GitHub no-reply email containing your public numeric account ID. Anyone can derive the stable filename from that ID and link weeks and models. Dates, volumes and resets may reveal work patterns. GitHub receives [normal authenticated request metadata](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement). A hosted agent may retain commands and output under its own settings.

Closing a PR or deleting a file cannot recall copies in forks, Git history or archives. Never upload a device export or paste session logs into an issue.

## Contribute one week

1. Choose **all registered models or one model** before publishing. Each GitHub account gets one file per completed Monday–Sunday GMT week. Both meters go in that file. Use `--week YYYY-MM-DD` with an earlier Monday to choose another week. Add your device exports if needed.

```sh
python3 observatory.py prepare --model all
```

2. Check the warnings, coverage, models and exact JSON. Verify that unrecorded speeds were Standard. Replace `PATH_TO_CANDIDATE` with the path printed by `prepare`. Preview the file offline and keep the SHA-256 value it prints. This value identifies exactly which file you reviewed.

```sh
python3 observatory.py submit "PATH_TO_CANDIDATE"
```

3. **Only if you want to publish**, read the [data terms](DATA-LICENSE). You must have the right to share these numbers and agree to release them under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Anyone can reuse them, including commercially, without attribution. Stop here if unsure.

4. Install [GitHub CLI](https://cli.github.com/), sign in and replace `YOUR_LOGIN` with the GitHub handle you intend to make public. Replace `PREVIEW_SHA256` with the value from step 2. Publishing requires that checksum. A missing or mismatched checksum stops the command before it contacts GitHub. It checks the active account before creating a fork, branch or commit. It uploads that one JSON file without staging your local files.

```sh
gh auth login --hostname github.com
python3 observatory.py submit "PATH_TO_CANDIDATE" --account YOUR_LOGIN --sha256 PREVIEW_SHA256 --publish --confirm-coverage --accept-cc0
```

5. Open the returned PR link. The owner checks **Verify**, reviews the data and decides whether to merge. If opening the PR fails after upload, check your public branch before retrying. Automated checks can catch inconsistencies and duplicates. They cannot authenticate the underlying logs.

### If you need to prepare again

You can safely repeat `prepare` after adding a device. Identical data reuses the same candidate. Changed data gets a separate filename. Preview the newly printed path before sharing.

A very busy week may exceed the 1 MiB or 2,200-span public limit. Your private report is still available. Retry with a single model and matching exports from the other devices, or keep the week private. Never split a week into multiple PRs.

## Ask a coding agent

> Use https://github.com/Caldwell-41/codex-usage-observatory and follow AGENTS.md. Analyse my last 21 days locally for all supported models. Check device coverage, exclusions and speed. Prepare my last completed GMT week. Show me the exact proposed public JSON, the GitHub account it would be linked to and the CC0 terms. Wait for my explicit approval, then open one data PR and give me the link. Leave merging to the owner.

For a private report only, ask the agent to stop after analysis. For a single model, replace “all supported models” with its ID.

## Compare models and weeks

Each dot shows the **average weighted tokens per 1%** that week. M means million. Each person counts once, regardless of how much they used. Each model has its own vertical scale. The dashed line averages the weekly means on that row. The date beside the mean and median tells you the latest week with enough people for that model.

Each dot needs at least ten qualifying accounts. For each account, we need to trace at least 20 points to that model alone on the same plan and limit, with the meter rising on at least two days. We chose 20 because a one-point difference is 5% of a 20-point total, compared with 20% of a five-point total.

An unusually high rate can pull the mean above the median. The bars show approximate 95% intervals, which can be too narrow with small or uneven samples.

The [trend analysis](METHODS.md#when-to-call-a-change-meaningful) compares the same people over one and two weeks. A signal needs at least ten matched people, a median change of at least 10% and two statistical checks. Two 9% drops compound to a 17.2% drop, so a two-week signal can appear without a one-week signal. We also check whether a one-week signal held up the following week.

**Does 1% buy the same value across models?** We calculate what the tokens would have cost at [fixed Standard API prices](METHODS.md#how-we-compare-api-value). We compare people who used both models in the same week and repeat the calculation using short-request prices throughout. This tests how much long requests affect the result. The subscription formula remains unknown.

To reproduce the community report in a clean clone, run

```sh
git pull --ff-only
python3 observatory.py community
```

Use `community --stdout` to print without saving, or `community --json` for aggregate data. To add your own completed weeks **privately**, use the folder printed by `analyse` and your numeric GitHub ID (available from `gh api user --jq .id`). An accepted week under the same ID takes precedence.

```sh
python3 observatory.py community --personal "PATH_TO_REPORT_FOLDER" --github-id YOUR_NUMERIC_ID
```

To rebuild the README charts from committed v3 submissions, run `python3 observatory.py charts`. Use `charts --check` to verify the files without changing them. These commands run offline and never accept a personal report. See [how to refresh the gallery](METHODS.md#publishing-community-charts).

## Licences

The software and documentation use the [MIT licence](LICENSE). Public v3 measurement submissions are contributed under [CC0 1.0](DATA-LICENSE). Running the tool, preparing a candidate or generating local reports grants no rights to private material. No data licence was provided for v1 or v2 files. The CC0 release only covers v3 contributions.

Run `python3 -m unittest discover -s tests -v` to test with synthetic sessions. The tests do not read your Codex home.
