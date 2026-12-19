<div align="center">

# Codex Usage Observatory

**Does 1% of your Codex subscription go as far as it used to?**

[![Models · 8 supported](https://img.shields.io/badge/Models-8_supported-2264ae?style=flat-square)](#supported-models) [![Analysis · local](https://img.shields.io/badge/Analysis-local-06746c?style=flat-square)](#run-a-private-report) [![Sharing · opt-in](https://img.shields.io/badge/Sharing-opt--in-6946a3?style=flat-square)](#privacy-at-a-glance)

</div>

One prompt might ask Codex to fix a typo. Another might ask it to review an entire project. Counting prompts or hours doesn’t give us a consistent way to compare subscription usage from week to week.

This independent project pairs token counts in Codex logs with changes in the usage meter. We estimate **how many weighted tokens 1% covers on average** for each supported OpenAI model and plan. We measure weekly and five-hour limits separately.

<picture>
  <source media="(max-width: 580px) and (prefers-color-scheme: dark)" srcset="media/community-narrow-dark.svg">
  <source media="(max-width: 580px)" srcset="media/community-narrow-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="media/community-dark.svg">
  <img src="media/community-light.svg" alt="Weighted tokens per 1% of a Codex limit. Each weekly average needs at least 10 qualifying contributors.">
</picture>

<div align="center">

[All charts and numbers](media/README.md) · [Contribute](#how-do-you-contribute) · [Run privately](#run-a-private-report) · [Methods](METHODS.md)

</div>

**Early result from one account.** From 13–18 December 2026, 1% of the Pro Lite weekly limit covered an average of **1.38 million weighted GPT-6.3 Astra tokens**. The sample is too small to predict what you’ll get. The community graph needs at least ten qualifying accounts.

<details>
<summary><strong>Where did 1.38 million come from?</strong></summary>

Over six days, 24,855 Astra calls used about 256 million weighted tokens. The weekly meter went up by 186 percentage points in total because it reset twice. **256 million ÷ 186 ≈ 1.38 million weighted tokens per 1%.**

| Pro Lite weekly limit | Points used | Weighted tokens per 1% |
|---|---:|---:|
| Before the first reset | 65 | 1.40 million |
| Between resets | 91 | 1.36 million |
| After the second reset | 30 | 1.39 million |

We saw no clear change after either reset. The last period was still in progress. The [approximate 95% confidence interval](METHODS.md#uncertainty-and-checks) for the overall rate was **1.32–1.43 million**. It reflects variation within one account. We need more accounts to estimate how much results vary between people.

The raw count was **18.59 million tokens per 1%**. Of those tokens, 98.4% were cached input, which gets a much lower weight. We excluded periods when Sol activity could have moved the same meter. This example is separate from the community graph.

</details>

<a name="compare-models-and-weeks"></a>

## How do I read the graph?

**Find the row for your model.** Dates run from left to right. Each dot shows the average number of weighted tokens people got for 1% of their limit that week.

If the line goes **up**, the same 1% covered more tokens. If it goes **down**, it covered fewer.

<details>
<summary><strong>What’s the difference between a point and a dot?</strong></summary>

A **point** measures how much of your limit you used. Going from 34% used to 37% used takes **3 percentage points**. If that work took 4.2 million weighted tokens, divide by 3 to get **1.4 million per 1%**.

A **dot** averages those rates across the accounts that qualified that week. Each account counts once, however much it used.

Codex records the percentage used as a whole number called `used_percent`. The same request can move both the weekly and five-hour meters, so we never add them together.

</details>

<details>
<summary><strong>What’s a weighted token?</strong></summary>

A token is a small piece of text or code. Codex can reuse text it’s seen before. That’s called **cached input**. We give it less weight because the published credit rates charge less for it.

For GPT-6.3 Astra, **20 cached input tokens count as one fresh input token**. One output token counts as five fresh input tokens. These [weights](METHODS.md#what-1-means) are estimates. OpenAI’s exact subscription formula is unknown.

</details>

<details>
<summary><strong>What do the numbers, dashed line and bars mean?</strong></summary>

- **1.4M** means 1.4 million weighted tokens per 1% of the limit.
- **The dashed line** averages the weekly dots shown in that row.
- **The vertical bar** shows an approximate 95% confidence interval. Longer bars mean the estimate is less precise. With small or uneven samples, the bars can be too short.
- **The big number** is the average for the latest week with enough data. The date tells you which week. The median is the middle value when you sort the accounts by their rates.

</details>

<details>
<summary><strong>Why are some weeks missing?</strong></summary>

A gap means too few accounts qualified that week. Each dot needs at least ten accounts on the same model, plan and limit. For each account, we need to trace at least 20 points to that model alone, with the meter rising on at least two days that week.

Codex reports whole percentages. A one-point difference is 20% of a five-point total, but only 5% of a 20-point total. That’s why we leave very small samples out of the graph.

</details>

<details>
<summary><strong>Does a lower dot mean my subscription changed?</strong></summary>

It might just mean different people contributed that week. We [compare the same accounts](METHODS.md#when-to-call-a-change-meaningful) over one and two weeks to see whether they also got fewer tokens. A signal needs at least ten matched accounts, a median change of at least 10% and two statistical checks. Even then, the graph can’t tell us what caused the change.

</details>

<details>
<summary><strong>How do I compare two models?</strong></summary>

Each row has its own scale. Compare the printed numbers for the same week, plan and limit. A higher dot in a different row can be misleading.

The lower graph uses accounts that ran both models that week. We estimate what the tokens covered by 1% would cost at [fixed API prices](METHODS.md#how-we-compare-api-value). Zero means equal value. If 1% covered `$1.00` of work on the reference model and `$1.10` on the other, that’s **+10%**. The graph shows the median difference across those accounts.

</details>

<a name="ask-a-coding-agent"></a>
<a name="contribute-one-week"></a>

## How do you contribute?

Give this prompt to a coding agent that can read your local Codex logs.

> Use https://github.com/Caldwell-41/codex-usage-observatory and follow AGENTS.md. Analyse my last 21 days locally for all supported models. Check for missing devices, excluded activity and unknown speeds. Prepare one file for my last completed week, Monday to Sunday GMT. Show me the exact file, warnings, GitHub login and CC0 terms. Wait for my explicit approval before uploading anything. Then open one pull request, give me the link and leave merging to the owner.

### Privacy at a glance

**Contributions are public and linked to your GitHub account.** The file includes dates, models, plan, speed, token totals, meter readings and resets. It leaves out prompts, replies, code, file paths and exact times. People can link your weeks together and infer work patterns.

Your file can become public on GitHub before the pull request opens. Copies can survive deletion. Share only data you can release under [CC0](DATA-LICENSE), which lets anyone reuse it. A hosted agent may retain commands and output.

<details>
<summary><strong>Exactly what stays private and what becomes public</strong></summary>

There’s no collection server, telemetry or background uploader. The ten-account minimum only affects what appears on the graph. Every uploaded contribution is public, even if it never appears on the graph.

| Step | What happens |
|---|---|
| Analyse | Reads local Codex sessions, which can contain sensitive material. Uses usage and settings metadata. Saves private reports, charts and weekly summaries. |
| Export a device | Saves precise times, resets, model selection, tier, usage, warnings and hashed keys for matching duplicate calls. Keep this file private. |
| Prepare or preview | Displays the exact proposed JSON. Preparation also saves it locally. Neither command contacts GitHub. |
| Publish | Uploads the reviewed JSON to GitHub. The public fork or branch can expose it before the pull request opens. |

**The public JSON includes** the GMT week and active days, plan, meter, reset order, opening and closing percentages, activity classification, model IDs, recorded or missing speed, input size bands, call counts and totals for uncached input, cache reads, cache writes and output including reasoning. It also names the data terms. Selecting `all` can reveal which models you used together. Excluded periods can still appear in the file.

**It leaves out** prompts, replies, code, tool output, project names, paths, credentials, IP addresses, machine names, Codex account and session IDs, device keys, exact event times, private reports and charts. The collector doesn't query T3's database.

**Your GitHub identity is visible.** The PR shows your handle. The commit uses your handle and a GitHub no-reply email containing your public numeric account ID. Anyone can derive the stable filename from that ID and link weeks and models. Dates, volumes and resets may reveal work patterns. GitHub receives [normal authenticated request metadata](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).

Closing a PR or deleting a file cannot recall copies in forks, Git history or archives. Never upload a device export or paste session logs into an issue.

</details>

<details>
<summary><strong>Contribute one week from the terminal</strong></summary>

For setup, see [Run a private report](#run-a-private-report).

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

</details>

## Run a private report

If you just want your own numbers, run the commands below. Once you have the code, the analysis runs offline. You don’t need a GitHub account.

Use Python 3.10 or newer. On Windows replace `python3` with `py -3`.

```sh
git clone https://github.com/Caldwell-41/codex-usage-observatory.git
cd codex-usage-observatory
python3 observatory.py analyse --model all --days 21
```

Open the printed `report.md` path. Reports and personal charts stay under `~/.codex-usage-observatory/` by default. You can also [download the ZIP](https://github.com/Caldwell-41/codex-usage-observatory/archive/refs/heads/main.zip) and run the last command from the extracted folder.

<details>
<summary><strong>Supported models and date ranges</strong></summary>

### Supported models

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

</details>

<a name="if-you-use-more-than-one-computer"></a>

<details>
<summary><strong>Combine devices on the same account</strong></summary>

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

</details>

<a name="read-the-results"></a>

<details>
<summary><strong>Read your results and troubleshoot missing data</strong></summary>

**Why can I see more than 100 points?** We add up increases on each meter across resets. If you use 70 points of your weekly limit, then another 40 after it resets, the report counts 110 weekly points. The same work can move the five-hour meter too, so we never add the two meters together.

- **Raw tokens** count input and output once. A high proportion of cached input can make this number very large.
- **Weighted tokens** express work in units of uncached input for that model. For GPT-6.3 Astra, 20 cache reads count as one uncached input token and one output token counts as five. The [weighting assumptions](METHODS.md#what-1-means) vary by model. Long requests get no extra subscription multiplier.
- **Mixed activity** occurs when several models use the same account meter. For example, if Astra and Sol run together while the meter rises from 20% to 23%, we record three shared points. Neither model gets those points in its rate. The all-model candidate keeps both token totals. A single-model candidate omits the shared period. The file doesn’t say whether you selected one model or all of them.
- **Speed** comes from Codex settings when available. Fast and other nonstandard tiers stay out of Standard estimates. Missing speed is labelled `unrecorded` and provisionally treated as Standard.
- **Uncertainty** grows with sparse activity, whole-number readings and missing work. A missing interval or rate means there wasn't enough usable evidence.

If no data appears, check `CODEX_HOME` or pass `--home /path/to/.codex`. Python 3.14+ reads Zstandard archives directly. On older Python versions, install `zstandard` in a virtual environment for compressed sessions. Install `tzdata` there if working-hour comparisons are unavailable.

</details>

<details>
<summary><strong>Reproduce the community report or compare your own weeks privately</strong></summary>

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

</details>

## Licences

The software and documentation use the [MIT licence](LICENSE). Public v3 measurement submissions are contributed under [CC0 1.0](DATA-LICENSE). Running the tool, preparing a candidate or generating local reports grants no rights to private material. No data licence was provided for v1 or v2 files. The CC0 release only covers v3 contributions.

Run `python3 -m unittest discover -s tests -v` to test with synthetic sessions. The tests do not read your Codex home.
