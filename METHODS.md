# Measurement and review guide · v4

## What 1% means

Each percentage point is an increase on one account-wide meter. Divide eligible tokens by the sum of eligible point increases for one model, plan and meter. A reset ends a window. A contributor can use more than 100 points across windows. The same calls can count toward two limits, so never add five-hour and weekly observations together.

**Raw tokens** equal input plus output. Cached input is a subset of input. Uncached input equals input minus cached input. Reasoning is included in output. The collector records a separate cache-write count when supplied and uses zero when absent. Nonzero writes are kept separate from rate estimates until their accounting is understood.

**Weighted tokens** use uncached input as the unit for each model. The [model registry](usage/models.py) uses integer ratios from the [standard credit rate card](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business) checked on 19 December 2026. Divide the weighted sum only once to preserve v1 arithmetic.

| Models | Uncached input | Cache read | Output |
|---|---:|---:|---:|
| GPT-6.3 Astra, GPT-6.2 Astra, GPT-6.2 Sol, GPT-6.1 Sol, GPT-6.1 Terra | 1 | 0.05 | 5 |
| GPT-6 Astra, GPT-6 Sol, GPT-6 Luna | 1 | 0.10 | 5 |

These weights are an approximation. Purchased credits, API prices and the included allowance can follow different rules. An equivalent token for one model need not have the same dollar value as one for another.

### Request size and speed

The collector checks **input per request, including cache reads**, before aggregation. Up to and including 272,000 is `short`. Above that is `long`. A pre-aggregated record covering multiple calls is `unknown`. The cutoff comes from the [API price table](https://developers.openai.com/api/docs/pricing/) for models with long-context rates. It is a fixed descriptive band across the registry. We apply **no long-context surcharge** to subscription estimates. [OpenAI documents this explicitly for GPT-6.1 Sol](https://help.openai.com/en/articles/20001275-agentic-tools-in-chatgpt). Other models remain an open question.

Use the exact `turn_context.model`. Read `service_tier` from the turn context and matching `event_msg.thread_settings_applied` records. Buffer only usage metadata until the turn ends, so a tier reported after the first call still applies. Missing fields cannot erase an explicit tier. When tier records disagree, exclude that turn from estimates. Two controlled Codex runs of GPT-6.2 Sol produced `thread_settings.service_tier` values of `priority` for Fast and `default` for Standard. This identifies the requested setting, without establishing what the server charged. The collector needs no T3 database.

- Store `default` and `standard` as `standard`. Preserve `priority`, `fast`, `ultrafast` and `flex` separately. These nonstandard tiers stay out of the Standard rate.
- Store absent speed as `unrecorded`. Personal reports provisionally count it as Standard. Require confirmation before public release. Unknown speed labels and unregistered models have no public token records.
- Inspect registered-model counts and the unregistered count in the local checks. Never copy an arbitrary log label into an export or filename.

## How we compare API value

The question is whether 1% of a given allowance buys the same dollar value of work on different models. We price the measured text tokens at a fixed set of Standard API list prices. The result is a **hypothetical API cost in USD**, separate from the subscription bill and purchased credits. Tool charges, regional uplifts, discounts and nonstandard tiers are outside the comparison.

The [reference snapshot](usage/pricing.py) is dated 19 December 2026. Rates are US dollars per million tokens, in the order **uncached input / cached input / output**.

| Model | Short | Long |
|---|---:|---:|
| Astra 6.3 and [6.2](https://developers.openai.com/api/docs/models/gpt-6.2-astra) | 8 / 0.40 / 40 | 16 / 0.80 / 60 |
| Sol 6.2 and [6.1](https://developers.openai.com/api/docs/models/gpt-6.1-sol) | 2 / 0.10 / 10 | 4 / 0.20 / 15 |
| Terra 6.1 | 1 / 0.05 / 5 | 2 / 0.10 / 7.50 |
| [Astra 6](https://developers.openai.com/api/docs/models/gpt-6-astra) | 10 / 1 / 50 | 20 / 2 / 75 |
| [Sol 6](https://developers.openai.com/api/docs/models/gpt-6-sol) | 2 / 0.20 / 10 | 4 / 0.40 / 15 |
| Luna 6 | 0.10 / 0.01 / 0.50 | 0.20 / 0.02 / 0.75 |

The [Standard API table](https://developers.openai.com/api/docs/pricing/) covers Astra 6.3, Sol 6.2, Terra 6.1 and Luna 6. Model links above cover the other versions. Apply the rate for the recorded request size to the entire request, including output. Sum the costs of isolated activity for one account, model, plan, meter and seven-day GMT window, then divide by the matching percentage points. Reprice the same activity at short rates as a sensitivity check. This separates the effect of long API requests from a change in the measured allowance.

If a size band or a price is unknown, omit that account’s whole model, plan, meter and week from **both** dollar figures. Otherwise the denominator could include work missing from the numerator. Keep its usable token measurements. The report gives separate contributor counts for token rates and priced rates.

Compare every model pair used by the same accounts on the same plan, meter and week. The first model in registry order is the reference. For each matched account calculate `100 × (other USD per point / reference USD per point − 1)`. Take the median of those differences, giving each account one vote. A result of +15% means the other model bought 15% more API value per point for the median pair. Comparing separate group averages can give a different answer. An interval spanning zero cannot establish equal pricing.

Keep the reference fixed across all observation dates, including historical data. When prices or supported models change, add a new dated snapshot, retain the old one and reprice the full history before comparing dates. Never splice together two snapshots. A new token band that cannot be reconstructed requires a new measurement version.

## From events to measurements

1. Scan active and archived Codex JSONL files once per selected home, including subagents. Use session metadata, turn context, tier settings and token counts. Count the last call when the cumulative total changes. This avoids adding inherited history on a fork. Repeated totals contribute meter readings only. Locally hash session identity, time, cumulative values and event type to deduplicate copies across devices. A conflicting copy is an error. A recorded tier takes precedence over an otherwise identical older copy missing that tier.
2. Merge all supplied devices on one timeline. Select counters by duration (10,080 or 300 minutes). Keep plan labels separate. Split on plan or expiry changes, allowing 20 seconds of expiry jitter. Determine windows before rounding times so a reset inside a ten-minute period cannot erase usage. Use a one-day lookback for the opening balance and read up to an hour beyond the requested end for exclusions. Once a meter moves to a new expiry, disregard later readings from a superseded window on that meter. The other meter on the same event remains usable. Count speed and write warnings after deduplication within the requested dates. Show undated or export-wide warnings separately.
3. With no prior reading, use zero near a recorded opening (within 30 minutes) or when the first reading is zero. Otherwise omit the first ten-minute interval and use its balance as the starting point. Use the maximum reading per interval within each window. Count only the increase above the previous high. Keep eligible calls when the percentage is flat. A flat update without a call can establish the balance but contributes no work observation to resampling. Flag increases without matching calls and omit them.
4. Retain one meter increase alongside the relevant model, speed and token totals. Ignore `codex-auto-review` tokens on the assumption that approval reviews are free. For each model, join activity on other models or excluded tiers with gaps of up to an hour. Omit the whole stretch and one ten-minute interval either side from that model's rate. Treat a changed token total with an unreadable meter as unpaired activity. Exclude unpaired activity and its neighbours. If a call has no usable meter, use the next reading only to re-establish the balance, even after an idle gap. A reset clears the gap. Separate points and tokens together. Delayed reporting beyond these buffers and unseen account use can still bias estimates.
5. Private reports split days at resets. Infer opening times as expiry minus duration. A full-limit extrapolation assumes the same rate throughout. Small changes may be obscured by whole percentages, reporting lag and incomplete coverage.

## Uncertainty and checks

For personal rates, draw 20,000 samples with replacement in circular blocks of six consecutive observed ten-minute readings within each retained stretch, truncating the last block as needed. Keep calls, counter increases and time labels together. Six readings may span gaps in activity. Recompute each rate and ratio per draw and use the 2.5th and 97.5th percentiles. Suppress rate intervals for at most six readings, degenerate draws or too many undefined results. Short stretches contribute little or no resampled variation. Fixed pseudorandom draws make repeats reproducible for fixed inputs and code.

The sensitivity check halves and doubles the cache and output weights separately. When multiple windows support it, fit each candidate rate through zero on rolling 12-reading totals from the other windows. Predict the held-out window and report root mean squared error in percentage points. The sums overlap and are used for prediction checks only.

Working hours mean weekdays 09:00–17:00 in London or any continental US zone from Eastern through Pacific, with local daylight saving. The combined comparison counts the overlap once. The comparison is exploratory. It measures neither server load nor causation. Personal confidence intervals capture variation in the observed sample. Incomplete coverage, weighting error and long-term changes remain sources of uncertainty.

## Public measurements

One v4 file covers up to 21 completed GMT dates, ending before today by default. Each account can contribute a date once across all models and meters. The path is `submissions/YYYY-MM-DD/<participant>.json` using the first covered date. The participant key is the first 24 hexadecimal characters of SHA-256 of the UTF-8 string `codex-observatory-v1/` followed by the public numeric GitHub author ID in decimal. Anyone can reproduce this key.

The top-level fields are `schema` (4), `license` (`CC0-1.0`), `start` (first date), `days` (strictly increasing integer offsets from 0 through at most 20, starting with 0) and `spans`. A covered date can have no activity. Unlisted dates are missing from this file. Offline preparation removes dates accepted under that GitHub ID before creating the file. Before upload the publisher checks the upstream tree against the contributor’s local Git blobs and checks their pending one-file data PRs for overlaps. A concurrent upload can still race this check. The base validator rejects any overlapping date, even with a different start or model. Local preparation grants no rights.

Each span supplies a covered GMT day offset from `start`, plan, meter, reset window number starting at 1, opening and closing percentages, status and a list of activity totals. Consecutive readings combine within a day, window and status until the model mix, tier, presence of writes or meter continuity changes. The activity list groups by registered model, speed and request size and includes calls, uncached input, cache reads, separate writes and output. A change of size band alone never splits the meter.

| Status | Meaning | Used for model rates? |
|---|---|---|
| `isolated` | One registered model with eligible activity | Yes |
| `mixed` | Multiple selected models shared a reading. The increase appears once. | No |
| `excluded` | A buffer, nonstandard tier or nonzero writes made the increase unsuitable for attribution | No |

Omit unknown balances, unrecognised plans, unexplained movement and periods containing unselected or invalid calls. In single-model mode those other calls only inform exclusions. Their model names and token totals stay out of the file. In all-model mode a mixed-only week can contribute useful counts without producing a model rate. At least one included span must have positive movement.

There are no precise event times, session keys, machine names or open text fields. The data supports reweighting but cannot reconstruct private ten-minute intervals or working-hour comparisons. The CLI requires the reviewed SHA-256, an explicit GitHub login, confirmation of device coverage and unrecorded speeds, and acceptance of the [CC0 terms](DATA-LICENSE). It checks the exact bytes before contacting GitHub. The checksum detects a changed file. It cannot establish who reviewed it. Selection mode stays private. One model in a contribution does not establish that it was the only one used.

### Compatibility

- Existing v1 data belongs to GPT-6.3 Astra. Existing v2 data names one Astra version and uses `<participant>.<model>.json`. Both remain readable. No data licence was provided for the older formats and the CC0 dedication does not apply to them. Their token totals lack request size and measured speed. Both retain the same weights. Older clients could miss Fast settings. The local report retains eligible historical observations in descriptive weekly levels. All signal tests and the public gallery use v3 and v4. Legacy data can therefore change a local weekly mean but cannot change a public signal. Existing records block another submission by that account for that week.
- Only v4 is accepted for new data. Existing v3 files retain their original Monday–Sunday estimates and block those dates. They use the same weights and speed checks as v4, but do not supply days to rolling windows. All chosen models for a date must be in one reviewed file. This also prevents an older client and a newer client from adding two paths for the same observations. Update before preparing or publishing. Old clients could expose a file on a fork before CI rejects it.
- Private v1 and v2 device exports work only with their original single model. A private v3 export records the selection and individual model activity. Use the same selection at import. Re-export from source logs to switch, since previously suppressed token counts cannot be reconstructed.

## Adding a future model

1. Confirm the exact model ID in a Codex catalogue or turn. Verify token subsets, meter cadence, settings and tier semantics. Use only safe lowercase IDs containing letters, digits, hyphens and single dots. Never infer a model from a family prefix.
2. Add reviewed integer weights to `MODELS` in [usage/models.py](usage/models.py), cite the source here and update the README. The all-model collector uses the registry. Keep published weights, `V1_MODEL` and `V2_MODELS` fixed. A revision to a weighting or measurement definition requires a version and comparability note.
3. Add a reviewed [price snapshot](usage/pricing.py), or explicitly leave the new model unpriced until verified. Append new model IDs to preserve the order of existing reference pairs.
4. Exercise exact and all-model selection, a switch within a session, private round trips, mixed spans, model isolation and old fixtures. Change `DEFAULT_MODEL` only by an explicit decision. A model change starts a separate series.

## When to call a change meaningful

`community-v3` builds one calendar per contributor across v4 files. For each covered date, look back six more GMT dates. Require all seven to be covered. A day with no activity contributes no tokens or points. A missing date breaks the window. Meter resets split measurements independently of these dates. When a window spans multiple files, only use a model observed in every contributing file. The public format keeps the selection mode private, so silence in another file cannot prove whether that model was selected. This conservative rule can exclude an idle model even when both files came from all-model collection. Neighbouring estimates share six days and are correlated. Only compare windows starting exactly seven or fourteen days apart for signals. Daily figures describe the final day for eligible accounts with isolated movement that day and never enter change tests.

The JSON field `week` remains the inclusive start of a seven-day period. `ending` is its last date. `through_day` is the latest submitted date. `contributor_weeks` counts complete account windows, which can overlap. `community-v2` used fixed weeks. We retain its weights, resampling seeds, eligibility and signal thresholds. Reproduce an older result at its published Git revision before comparing verdicts. `python3 observatory.py community --json` prints the analysis version, price snapshot, coverage counts, weekly estimates and model comparisons without participant keys. The JSON field `median` is the weekly weighted token median. `mean` is the arithmetic mean of the individual weighted token rates. Prices are USD per point and changes are in percent. With `--personal` the output is private.

1. **Coverage.** Require at least 20 isolated percentage points across two days with meter movement for each account, model, plan, meter and complete seven-day GMT window. At 20 points a single point is 5% of the denominator. Several gaps can make the error larger. Exclude thinner records from community estimates.
2. **Levels.** Compute one rate per account before averaging. A person who used 80 points has the same influence on the mean as someone who used 20. Report the median as a check on unusually large observations. The people present can change each week.
3. **Changes.** Compare each person with themselves in successive non-overlapping seven-day windows on the same model, plan and meter. Report the median of `100 × (new weighted rate / old weighted rate − 1)`. Negative means fewer weighted tokens per point. Also compare directly with the first week with 10 eligible v3 or v4 accounts for each series. That baseline can move when earlier data is contributed. The baseline comparison is descriptive and can span missing weeks. A gap never counts as an adjacent week.
4. **Intervals.** Require 10 people for a weekly interval or 10 matched people for a paired interval. Resample accounts with replacement 20,000 times and use the 2.5th and 97.5th percentiles of the mean or median. Keep each person's paired change intact. Fixed seeds by sample size keep results reproducible. These are approximate 95% intervals for individual estimates. With small or skewed samples they can be too narrow, especially for the mean. A single extreme value has much less influence on the median. Neither statistic can correct missing work.
5. **Signals.** Require a median paired change of at least 10% in either direction, an interval excluding zero and a two-sided exact sign test with Holm-adjusted p ≤ 0.05. Round changes to 12 decimal places in percentage units to avoid floating-point artefacts at ties and exactly 10%. The sign test drops ties. The 10% cutoff is a practical choice for the estimate. Its interval may extend inside ±10%.
6. **Two-week changes.** For three consecutive non-overlapping seven-day windows A, B and C, compare C with A for at least 10 people who qualified in all three. Test this even when A to B showed no signal. Show the result separately in the report and gallery. For example, two successive 9% drops give a 17.19% drop overall.
7. **Confirmation.** A two-week signal also confirms an A-to-B signal if the returning group still shows an A-to-B median change of at least 10% and all three estimates agree in direction. This tests whether a change held up even if B and C were flat relative to one another. The two estimates share people and a starting week. They are correlated.

### Which tests count together

For each **ending date**, apply Holm separately to two sets of tests. The first includes every eligible one-week and two-week change ending that day, across models, plans and meters. The second includes every eligible same-week model pair at the reference API prices. Include every eligible test before checking the effect size or prior signals. Baseline and short-price comparisons are descriptive.

Adding a later week leaves earlier test counts and decisions unchanged. The older `community-v1` adjustment pooled all dates, which could revoke an earlier signal even when the underlying observations stayed fixed. The new adjustment controls the chance of a false positive within each set on that date only. Repeated daily monitoring creates more opportunities for false positives. Ten matches is a minimum. With ten non-tied changes all in the same direction, the smallest two-sided p is 0.001953125. Even that can miss the threshold when many comparisons end together.

A late contribution for an earlier week can change its estimates and the comparisons that use it. To recover an originally published decision, use the gallery commit and the method version recorded there. Volunteer accounts may share workloads or belong to the same person. A signal cannot establish a change in policy or rule out changes in workload, coverage or collection.

## Publishing community charts

Merge the reviewed data PR on `main`. A submission still contains only its single JSON file and passes the trusted base validator. The [workflow](.github/workflows/checks.yml) runs **Verify** and then **Publish community charts**. The README loads the four image variants and links to the [live gallery](https://github.com/Caldwell-41/codex-usage-observatory/tree/community-charts). GitHub may cache the images briefly.

Only the publication job on the upstream repository’s `main` pushes has write access. It starts from a fresh checkout of the verified commit, generates and checks the gallery, then pushes only the Markdown table and generated SVGs to `community-charts`. The job runs serially, skips stale revisions and unchanged output, and never force-pushes. Each gallery commit names the source commit on `main`. To recover from a failed publication, rerun the workflow on the latest `main` commit.

To reproduce the gallery offline from a clean checkout of the source commit, run

```sh
python3 observatory.py charts
python3 observatory.py charts --check
```

Local `media/` is ignored by Git. **Verify** rejects tracked media there, regenerates the gallery and checks it against the committed submissions. The empty-dataset example is checked against [reference files](tests/example-gallery). If you intentionally change the example, update those files in the code PR. The local chart command never pushes or opens a PR.

The chart generator requires a clean Git submissions directory. It refuses untracked or modified files and Git index flags that can hide changes (`skip-worktree` and `assume-unchanged`). It reads validated v3 and v4 CC0 files only and accepts no private paths, exports or personal overlays. Running `community --personal` cannot change the gallery. Only generated files carry the marker that permits refreshing or retiring an old chart. Each chart has wide and narrow versions in light and dark colours. The accompanying table gives sample sizes and available estimates.

If no public account meets the [coverage rule](#when-to-call-a-change-meaningful), show the [worked example](README.md#methodology-v1) with a one-account warning. Its three rounded rates describe one account over six days split by two resets. The overall rate uses all 186 points. These figures are part of the documentation. They never enter a submission, community series, interval or statistical test. The first eligible public rate replaces the entire example.

- Plot up to nine daily seven-day averages ending with the most recent eligible rate. A v3-only gallery retains its weekly axis. Show the latest submission date separately. Feature a plan and meter from the latest eligible week, preferring weekly limits and then Pro Lite. The gallery shows the other groups separately.
- Show the number of eligible accounts under each dot. A week with one to nine accounts gets a hollow dot and a preliminary warning. A week with none breaks the line. Only show intervals from 10 accounts and change tests from 10 matched accounts. Apply all [signal checks](#when-to-call-a-change-meaningful).
- Each model has its own scale. Date the mean and median at left for the latest visible week with at least 10 accounts, or the latest available week if all are preliminary. The dashed line gives each displayed weekly mean equal weight, including preliminary weeks. It differs from the fixed, matched baseline in the report.
- Show mean API value beside the token mean only if at least 10 accounts qualify and every one can be priced. The table can show a smaller priced group if at least 10 remain. The lower chart requires at least 10 matched accounts per pair in the latest eligible week for that plan and meter. Show the first qualifying reference in registry order and list every qualifying pair in the table.

## Where rules live

| Decision and owner | Check together | Synthetic case |
|---|---|---|
| Model, speed and size · [registry](usage/models.py), [collector](usage/collect.py) | Live and imported calls | 272,000 vs 272,001 input tokens including cache |
| [Meter attribution](usage/meter.py) | [Personal](usage/report.py) and [weekly](usage/data.py) rates | Shared increase or stale reading after reset |
| [Fields and eligibility](usage/data.py) | Preview, [gate](usage/gate.py), [report](usage/community.py) | 19 vs 20 points, movement on one vs two days |
| [Publication](usage/publish.py) | [CLI](observatory.py) and approved file | Missing or changed checksum blocks network access |
| [API prices](usage/pricing.py) | Weekly totals and matched pairs | Unknown size excludes entire rate from pricing |
| [Statistics](usage/community.py) | JSON, Markdown, [gallery](usage/gallery.py) | Later weeks preserve earlier verdicts |
| [Gallery](usage/gallery.py) and [SVG](usage/charts.py) | README, tables, [Verify](.github/workflows/checks.yml) | Nine vs ten people, sparse latest week, edited SVG |

## Maintainer review

1. Require **Verify** against current `main`. A measurement PR adds one regular, non-executable CC0 JSON file and nothing else. Inspect the diff and workflow before approving first-time runs. The trusted base validator checks the proposed merge. Never trust a workflow changed by the submission.
2. Review author key, completed dates, coverage and validation summary. The [validator](usage/data.py) checks canonical encoding, size (1 MiB), fields, models, integer bounds, size bands, ordering, meter movement, resets and duplicates.
3. Investigate isolated spans averaging at least 10 points per call, even without history. With five or more eligible past records, also check rates below half or above twice the series median. Check devices, account mixing and speeds without requesting logs. These warnings alone do not disqualify a submission. The validator blocks repeated whole files and identical seven-day measurement sets with movement on two or more days across accounts or shifted to other dates. Overlapping windows can reuse the same observations on their original dates. It normalises reset ordinals within each date so splitting a file does not hide a copy. Watch for near-duplicates and multiple identities. Validation cannot prove authenticity or completeness.
4. Only the owner merges reviewed data. Refresh `main`, run `python3 observatory.py community` and report eligible and matched counts, uncertainty and revision. Keep private material outside Git.
