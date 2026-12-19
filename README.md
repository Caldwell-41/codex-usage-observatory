<div align="center">

# Codex Usage Observatory

**Does 1% of your Codex subscription go as far as it used to?**

[![Models · 8 supported](https://img.shields.io/badge/Models-8_supported-2264ae?style=flat-square)](#supported-models) [![Analysis · local](https://img.shields.io/badge/Analysis-local-06746c?style=flat-square)](#run-a-private-report) [![Sharing · opt-in](https://img.shields.io/badge/Sharing-opt--in-6946a3?style=flat-square)](#privacy-at-a-glance)

</div>

Counting prompts or hours can’t reliably tell us whether the same work uses more of a Codex limit over time. We pair logged tokens with increases in the usage meter to estimate **how many weighted tokens 1% covers** for each supported OpenAI model, plan and limit.

This is a first attempt. The method may have flaws, and we’ll improve it as we learn. Anyone can use the [MIT-licensed code](LICENSE) and public v3 and v4 measurements released under [CC0](DATA-LICENSE) to reproduce the community analysis and explore new questions as the sample grows.

<picture>
  <source media="(max-width: 580px) and (prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Caldwell-41/codex-usage-observatory/community-charts/community-narrow-dark.svg">
  <source media="(max-width: 580px)" srcset="https://raw.githubusercontent.com/Caldwell-41/codex-usage-observatory/community-charts/community-narrow-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Caldwell-41/codex-usage-observatory/community-charts/community-dark.svg">
  <img src="https://raw.githubusercontent.com/Caldwell-41/codex-usage-observatory/community-charts/community-light.svg" alt="Weighted tokens per 1% of a Codex limit. Results from fewer than ten accounts are preliminary. The linked table lists values and account counts.">
</picture>

<div align="center">

[All charts and numbers](https://github.com/Caldwell-41/codex-usage-observatory/tree/community-charts) · [Contribute](#how-do-you-contribute) · [Run privately](#run-a-private-report) · [Methodology](#methodology-v1)

</div>

<a name="compare-models-and-weeks"></a>

## How do I read the graph?

Read the dots from left to right. **Up** means more weighted tokens for the same 1% of your limit. **Down** means fewer. **1.4M** means 1.4 million tokens. **One point** is 1% of the limit.

<details>
<summary><strong>What do the dots and lines mean?</strong></summary>

- **In the one-account example**, vertical lines mark resets. A reset splits a day, so its date appears in both periods. The dashed line shows the mean across all 186 percentage points. Whole-number meter readings make small differences hard to interpret.
- **In community results**, each dot averages the seven days ending on that date. Neighbouring dots share six days. The number below it counts the accounts. A hollow dot means fewer than ten. A gap means no eligible data.
- **The dashed line** gives each dot equal weight, even when the account counts differ. Vertical bars through the dots show approximate 95% intervals when available. Longer bars mean more uncertainty.

</details>

<details>
<summary><strong>Why count weighted tokens?</strong></summary>

A token is a small piece of text or code. Codex can reuse text it has already read. That costs fewer credits than reading new text. Giving each type of token a different weight makes it easier to compare weeks when the amount of reuse changes.

</details>

<details>
<summary><strong>Does a lower dot mean my subscription changed?</strong></summary>

Different people may have contributed that week. We [compare the same accounts](METHODS.md#when-to-call-a-change-meaningful) in separate seven-day periods to check whether they also got fewer tokens. Even a clear change can’t tell us what caused it.

Compare numbers within one model, plan and limit. Each model has its own scale. When enough people use two models, a separate graph compares the [API value](METHODS.md#how-we-compare-api-value) of the work that 1% covered.

</details>

<a name="ask-a-coding-agent"></a>
<a name="contribute-one-week"></a>

## How do you contribute?

Give this prompt to a coding agent that can read your local Codex logs.

> Follow AGENTS.md at https://github.com/Caldwell-41/codex-usage-observatory to analyse and contribute my last 21 days of Codex usage across all supported models. Ask for my approval before uploading anything.

Contribute any day. The file covers up to 21 complete GMT days through yesterday. It skips dates already accepted for your GitHub account. Today’s activity appears in your private report. You can contribute it once the GMT day ends.

### Privacy at a glance

**Contributions are public and linked to your GitHub account.** Your account could be the only one behind a dot. The file includes dates, models, plan, speed, token totals, meter readings and resets. It leaves out prompts, replies, code, file paths and exact times. People can link your contributions together and infer work patterns.

Your file can become public on GitHub before the pull request opens. Copies can survive deletion. Share only data you can release under [CC0](DATA-LICENSE), which lets anyone reuse it. A hosted agent may retain commands and output.

<details>
<summary><strong>Exactly what stays private and what becomes public</strong></summary>

There’s no collection server, telemetry or background uploader. Every uploaded contribution is public, even if it never qualifies for the graph.

| Step | What happens |
|---|---|
| Analyse | Reads local Codex sessions, which can contain sensitive material. Uses usage and settings metadata. Saves private reports, charts and daily measurements. |
| Export a device | Saves precise times, resets, model selection, tier, usage, warnings and hashed keys for matching duplicate calls. Keep this file private. |
| Prepare or preview | Displays the exact proposed JSON. Preparation also saves it locally. Neither command contacts GitHub. |
| Publish | Uploads the reviewed JSON to GitHub. The public fork or branch can expose it before the pull request opens. |

**The public JSON includes** covered GMT dates and active days, plan, meter, reset order, opening and closing percentages, activity classification, model IDs, recorded or missing speed, input size bands, call counts and totals for uncached input, cache reads, cache writes and output including reasoning. It also names the data terms. Selecting `all` can reveal which models you used together. Excluded periods can still appear in the file.

**It leaves out** prompts, replies, code, tool output, project names, paths, credentials, IP addresses, machine names, Codex account and session IDs, device keys, exact event times, private reports and charts. The collector doesn't query T3's database.

**Your GitHub identity is visible.** The PR shows your handle. The commit uses your handle and a GitHub no-reply email containing your public numeric account ID. Anyone can derive the stable filename from that ID and link dates and models. Dates, volumes and resets may reveal work patterns. GitHub receives [normal authenticated request metadata](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).

Closing a PR or deleting a file cannot recall copies in forks, Git history or archives. Never upload a device export or paste session logs into an issue.

</details>

<details>
<summary><strong>Contribute from the terminal</strong></summary>

For setup, see [Run a private report](#run-a-private-report).

1. Choose **all registered models or one model**. Include all your devices and both meters in one file. Use a current checkout so the tool can skip dates already accepted for your account. Check any pending PRs before submitting again. Sign in to [GitHub CLI](https://cli.github.com/) and get your numeric ID. The preparation step stays offline.

```sh
gh auth login --hostname github.com
gh api --hostname github.com user --jq .id
python3 observatory.py prepare --model all --github-id YOUR_NUMERIC_ID
```

Replace `YOUR_NUMERIC_ID` with the number printed above. Use `--days 7` for a shorter period or `--end YYYY-MM-DD` to stop before a particular GMT date. Returning four days after your last accepted submission normally adds four new dates. You can’t add another model to an accepted date later.

2. Check the warnings, coverage, models and exact JSON. Verify that unrecorded speeds were Standard. Replace `PATH_TO_CANDIDATE` with the path printed by `prepare`. Preview the file offline and keep the SHA-256 value it prints. This value identifies exactly which file you reviewed.

```sh
python3 observatory.py submit "PATH_TO_CANDIDATE"
```

3. **Only if you want to publish**, read the [data terms](DATA-LICENSE). You must have the right to share these numbers and agree to release them under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Anyone can reuse them, including commercially, without attribution. Stop here if unsure.

4. Replace `YOUR_LOGIN` with the GitHub handle you intend to make public. Replace `PREVIEW_SHA256` with the value from step 2. Publishing requires that checksum. A missing or mismatched checksum stops the command before it contacts GitHub. It checks your account, accepted data and pending submissions before creating a fork, branch or commit. It uploads that one JSON file without staging your local files.

```sh
gh api --hostname github.com user --jq .login
python3 observatory.py submit "PATH_TO_CANDIDATE" --account YOUR_LOGIN --sha256 PREVIEW_SHA256 --publish --confirm-coverage --accept-cc0
```

5. Open the returned PR link. The owner checks **Verify**, reviews the data and decides whether to merge. If opening the PR fails after upload, check your public branch before retrying. Automated checks can catch inconsistencies and duplicates. They cannot authenticate the underlying logs.

### If you need to prepare again

You can safely repeat `prepare` after adding a device. Identical data reuses the same candidate. Changed data gets a separate filename. Preview the newly printed path before sharing.

A file may exceed the 1 MiB or 2,200-span public limit. Try fewer days or one model with matching device exports. If the tool finds no new dates or no usable meter movement, keep your report private.

</details>

<a name="methodology-v1"></a>

<details>
<summary><strong>Methodology v1</strong></summary>

This is the first public overview. The [technical guide](METHODS.md) describes the analysis (`community-v3`) and the measurement format (schema v4).

### What counts as 1%?

When Codex goes from **34% used to 37% used**, that’s **3 percentage points**. We add up the increases on either side of each reset. The same work can move both the weekly and five-hour meters, so we calculate each limit separately.

### How do we calculate the rate?

We divide each model’s [published Standard credit rates](METHODS.md#what-1-means) by its rate for new input. On GPT-6.3 Astra, 20 cached input tokens count as much as one new input token. One output token counts as much as five.

**Astra 6.3 weighted tokens = uncached input × 1 + cached input × 0.05 + output × 5.**

Cached input means cache reads. We subtract it from total input to get uncached input. Output already includes reasoning. We exclude calls with nonzero cache writes.

Divide the model’s eligible weighted tokens by the percentage points we can trace to that model alone. In the **one-account Pro Lite example**, the weekly meter reset twice in six days (13–18 December 2026 GMT). The three periods used 65, 91 and 30 points. The last was still in progress.

**About 256 million ÷ 186 ≈ 1.38 million weighted Astra tokens per 1%.** We divide the totals before rounding. Periods that used more points carry more weight. This example stays separate from community data.

### Which results can we show?

An account qualifies for a model, plan and limit if we can trace at least **20 points** to that model alone, with the meter rising on at least **two days** in seven consecutive completed GMT days. We divide each account’s weighted tokens by its points over those seven days, then average the account results equally. A missing date breaks the window. A covered day with no activity is fine. If those seven days span several files, the model must appear in every file because we can’t tell which models the contributor selected.

We plot a point as soon as **one account qualifies**. Community intervals require **at least ten accounts**. We [flag a change](METHODS.md#when-to-call-a-change-meaningful) by comparing the same accounts against the preceding seven days, with at least **ten matched accounts**, a median change of at least 10% in either direction, an interval that excludes zero and a statistical test that passes after adjusting for multiple comparisons.

### Where do the intervals come from?

We recalculate the result **20,000 times**. For a personal report, we randomly pick groups of six nearby readings so that bursts of work stay together. For community results, we pick whole accounts and keep each account’s paired measurements together. The same group or account can be picked more than once.

The middle 95% of those results gives an approximate interval. It shows how much the estimate varies with the sample. It can be too narrow when samples are small or uneven. It can’t correct missing work or incorrect weights.

### Assumptions

**For the same model and speed, we assume that `$1` worth of cached input, `$1` worth of uncached input and `$1` worth of output use the same share of your subscription.** OpenAI’s actual subscription formula may weight them differently.

The dollar amounts are shorthand for the relative weights. The published credit ratios match the short-request API price ratios we use within each model. A dollar of API usage may cover a different share of a limit on another model.

- **Long inputs.** We assume no extra subscription charge for long inputs. The separate [API-value comparison](METHODS.md#how-we-compare-api-value) uses fixed API prices, including long-request rates where applicable.
- **Coverage.** We assume the logs cover one account across all its devices. Work elsewhere can move the same meter.
- **Timing.** We match calls to nearby meter increases. Codex reports only whole percentages. Rounding and delays can put usage in the wrong period. We exclude mixed-model periods from model rates.
- **Speed and reviews.** We provisionally treat missing speed as Standard and ask contributors to confirm it. We exclude known nonstandard speeds such as Fast and assume automated approval reviews use no allowance.
- **Who contributes.** Volunteers may use Codex differently from other users. A small sample is especially sensitive to one unusual account.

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
python3 observatory.py prepare --model all --github-id YOUR_NUMERIC_ID --include "PATH_TO_DEVICE.jsonl"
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

Use `community --stdout` to print without saving, or `community --json` for aggregate data. To add your own completed days **privately**, use the folder printed by `analyse` and your numeric GitHub ID (available from `gh api user --jq .id`). An accepted date under the same ID takes precedence.

```sh
python3 observatory.py community --personal "PATH_TO_REPORT_FOLDER" --github-id YOUR_NUMERIC_ID
```

GitHub Actions refreshes the public charts after merges to `main`. Run `python3 observatory.py charts` to reproduce them locally in `media/`. The generator uses committed v3 and v4 submissions and shows the worked example until a public rate qualifies. Use `charts --check` to verify the files without changing them. These commands run offline and never accept a personal report. See [how to refresh the gallery](METHODS.md#publishing-community-charts).

</details>

## Licences

The software and documentation use the [MIT licence](LICENSE). Public v3 and v4 measurement submissions are contributed under [CC0 1.0](DATA-LICENSE). Running the tool, preparing a candidate or generating local reports grants no rights to private material. No data licence was provided for v1 or v2 files. The CC0 release only covers v3 and v4 contributions.

Run `python3 -m unittest discover -s tests -v` to test with synthetic sessions. The tests do not read your Codex home.

---

Codex Usage Observatory is an independent project with no affiliation to OpenAI. Estimates reflect the accounts measured. OpenAI’s exact subscription formula is unknown.
