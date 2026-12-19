# Measurement and review guide · v3

## What 1% means

Each percentage point is an increase on one account-wide meter. Divide eligible tokens by the sum of eligible point increases for one model, plan and meter. A reset ends a window. A contributor can use more than 100 points across windows. The same calls can count toward two limits, so never add five-hour and weekly observations together.

**Raw tokens** equal input plus output. Cached input is a subset of input. Uncached input equals input minus cached input. Reasoning is included in output. The collector records a separate cache-write count when supplied and uses zero when absent. Nonzero writes are kept separate from rate estimates until their accounting is understood.

**Weighted tokens** use uncached input as the unit for each model. The v3 [model registry](usage/models.py) uses integer ratios from the [standard credit rate card](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business) checked on 19 December 2026. Divide the weighted sum only once to preserve v1 arithmetic.

| Models | Uncached input | Cache read | Output |
|---|---:|---:|---:|
| GPT-6.3 Astra, GPT-6.2 Astra, GPT-6.2 Sol, GPT-6.1 Sol, GPT-6.1 Terra | 1 | 0.05 | 5 |
| GPT-6 Astra, GPT-6 Sol, GPT-6 Luna | 1 | 0.10 | 5 |

These weights are an approximation. Purchased credits, API prices and the included allowance can follow different rules. An equivalent token for one model need not have the same dollar value as one for another. Neither the collector nor the community report estimates a cross-model subscription price.

### Request size and speed

The collector checks **input per request, including cache reads**, before aggregation. Up to and including 272,000 is `short`. Above that is `long`. A pre-aggregated record covering multiple calls is `unknown`. The cutoff comes from the [API price table](https://developers.openai.com/api/docs/pricing/) for models with long-context rates. It is a fixed descriptive band across the registry. We apply **no long-context surcharge** to subscription estimates. [OpenAI documents this explicitly for GPT-6.1 Sol](https://help.openai.com/en/articles/20001275-agentic-tools-in-chatgpt). Other models remain an open question.

Use the exact `turn_context.model`. Read `service_tier` from the turn context and matching `event_msg.thread_settings_applied` records. Buffer only usage metadata until the turn ends, so a tier reported after the first call still applies. Missing fields cannot erase an explicit tier. When tier records disagree, exclude that turn from estimates. Two controlled Codex runs of GPT-6.2 Sol produced `thread_settings.service_tier` values of `priority` for Fast and `default` for Standard. This identifies the requested setting, without establishing what the server charged. The collector needs no T3 database.

- Store `default` and `standard` as `standard`. Preserve `priority`, `fast`, `ultrafast` and `flex` separately. These nonstandard tiers stay out of the Standard rate.
- Store absent speed as `unrecorded`. Personal reports provisionally count it as Standard. Require confirmation before public release. Unknown speed labels and unregistered models have no public token records.
- Inspect registered-model counts and the unregistered count in the local checks. Never copy an arbitrary log label into an export or filename.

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

Each contribution covers one completed Monday–Sunday GMT week. Both selection modes use `submissions/YYYY-MM-DD/<participant>.json`. The participant key is the first 24 hexadecimal characters of SHA-256 of the UTF-8 string `codex-observatory-v1/` followed by the public numeric GitHub author ID in decimal. Anyone can reproduce this key.

The top-level JSON fields are `schema` (3), `license` (`CC0-1.0`), `week` (the Monday) and `spans`. The licence field describes the proposed public release. Local preparation does not release any data.

Each span supplies the GMT day number (Monday is 0), plan, meter, reset window number starting at 1, opening and closing percentages, status and a list of activity totals. Consecutive readings combine within a day, window and status until the model mix, tier, presence of writes or meter continuity changes. The activity list groups by registered model, speed and request size and includes calls, uncached input, cache reads, separate writes and output. A change of size band alone never splits the meter.

| Status | Meaning | Used for model rates? |
|---|---|---|
| `isolated` | One registered model with eligible activity | Yes |
| `mixed` | Multiple selected models shared a reading. The increase appears once. | No |
| `excluded` | A buffer, nonstandard tier or nonzero writes made the increase unsuitable for attribution | No |

Omit unknown balances, unrecognised plans, unexplained movement and periods containing unselected or invalid calls. In single-model mode those other calls only inform exclusions. Their model names and token totals stay out of the file. In all-model mode a mixed-only week can contribute useful counts without producing a model rate. At least one included span must have positive movement.

There are no precise event times, session keys, machine names or open text fields. The data supports reweighting but cannot reconstruct private ten-minute intervals or working-hour comparisons. Publication requires an explicit GitHub login, confirmation of device coverage and missing speeds, and acceptance of the [CC0 terms](DATA-LICENSE). The documented command also checks the reviewed SHA-256 locally before contacting GitHub. Selection mode stays private. One model in a contribution does not establish that it was the only one used.

### Compatibility

- Existing v1 data belongs to GPT-6.3 Astra. Existing v2 data names one Astra version and uses `<participant>.<model>.json`. Both remain readable. No data licence was provided for the older formats and the v3 dedication does not apply to them. Their token totals lack request size and measured speed. Both retain the same weights. Older clients could miss Fast settings. Weekly medians include eligible historical observations, but comparisons never pair a v1 or v2 observation with a v3 observation. Existing records block another submission by that account for that week.
- Only v3 is accepted for new data. All supported models for a week must be included in one reviewed file. This also prevents an older client and a newer client from adding two paths for the same observations. Update before preparing or publishing. Old clients could expose a file on a fork before CI rejects it.
- Private v1 and v2 device exports work only with their original single model. A private v3 export records the selection and individual model activity. Use the same selection at import. Re-export from source logs to switch, since previously suppressed token counts cannot be reconstructed.

## Adding a future model

1. Confirm the exact model ID in a Codex catalogue or turn. Verify token subsets, meter cadence, settings and tier semantics. Use only safe lowercase IDs containing letters, digits, hyphens and single dots. Never infer a model from a family prefix.
2. Add reviewed integer weights to `MODELS` in [usage/models.py](usage/models.py), cite the source here and update the README. The all-model collector uses the registry. Keep published weights, `V1_MODEL` and `V2_MODELS` fixed. A revision to a weighting or measurement definition requires a version and comparability note.
3. Exercise exact and all-model selection, a switch within a session, private round trips, mixed spans, model isolation and old fixtures. Change `DEFAULT_MODEL` only by an explicit decision. A model change starts a separate series.

## When to call a change meaningful

Version 3 retains the original screening thresholds for isolated activity. They are not a guarantee of statistical power.

1. Use completed GMT calendar weeks. Within the same model, plan and meter require at least 20 observed points across two or more days with movement in **each** week. At 20 points, one point is 5% of the denominator. Multiple gaps can increase the error. Smaller records are labelled thin and excluded from trend estimates.
2. Show the weekly median, then separately compare only people present in both adjacent weeks. For each, compute 100 × (new rate / previous rate − 1). Use the median of those paired changes. A prolific contributor has one vote, just like everyone else. A negative result means fewer weighted tokens per point.
3. Require at least 10 pairs. Resample the paired changes by person 20,000 times to form a pointwise 95% interval for the median. Also run a two-sided exact sign test on the nonzero changes. Apply Holm's correction across eligible model, plan, meter and week comparisons in the current report.
4. Flag a **signal** when the absolute median change is at least 10%, the interval excludes zero and the adjusted p-value is at most 0.05. Ten percent is a practical threshold chosen for this project. The interval need not lie entirely beyond 10%. Require confirmation in fresh data before describing a change as sustained.

A changing contributor mix can move the weekly median without a paired signal. Contributors are volunteers, accounts need not correspond to independent people, and repeated monitoring across future reports adds opportunities for false alarms. The correction applies within a single report. The procedure cannot identify a change to a provider's policy or distinguish it from a correlated change in workloads or data collection.

## Maintainer review

1. Require **Verify** against the latest `main` before merging. Confirm a measurement PR adds one ordinary JSON file, uses the CC0 release terms and changes nothing else. Inspect the diff and workflow before approving a first-time contributor's run. The gate checks the proposed merge blob using the base validator. Do not rely on a check whose workflow the PR also modifies.
2. Check the author key, completed week, coverage and validation summary. Validation enforces canonical encoding, size (1 MiB), allowed fields and model IDs, integer bounds, size bands, ordering, meter movement, resets and duplicate histories. An isolated span averaging at least 10 percentage points per call prompts a coverage check, even without historical data. This is a review cue only. With five eligible historical records, rates outside half to twice the series median also get a review note. Investigate missing devices, mixed accounts, speeds and implausible rates without requesting raw logs.
3. Only the maintainer merges reviewed data. Matching measurement sets, including whole files relabelled under another model or week, are blocked. Near-duplicates and multiple identities need judgement. Passing validation cannot prove the logs are authentic or complete.
4. Refresh local `main` and run `python3 observatory.py community`. Report eligible counts, matched counts and uncertainty. Record the repository revision alongside any released analysis. Keep private exports, reports, personal graphs and posts outside Git.
