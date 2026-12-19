# Measurement and review guide · v2

## What 1% means

Each percentage point is an increase on one account-wide meter. For each plan and meter, add up eligible tokens and divide by the sum of eligible point increases. A reset ends a window. A contributor can use more than 100 points across windows. The same calls can count toward two limits, so never add five-hour and weekly observations together.

For standard GPT-6.3 and GPT-6.2 Astra the raw total is input plus output. Cached input is a subset of input. Reasoning is part of output. The weighted total is uncached input + 0.05 × cached input + 5 × output. We use relative price weights as an approximation to subscription usage. Compare the [credit rate card](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business) before changing them. Published credit prices do not establish the included allowance formula. Keep other models and tiers separate.

## Adding a future model

The [model registry](usage/models.py) is the source of truth for exact IDs and immutable weights. Both currently registered Astra models have the same standard credit ratios in the [published table](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business). Subscription weighting remains an estimate.

1. Confirm the actual ID in a turn record and check that token subsets, counter durations, cadence and speed have compatible meanings. Use only a filename-safe ID of lowercase letters, digits, hyphens and single dots. Never use a user-supplied label as a model.
2. Add an entry to `MODELS` with the documented cache-read and output rates divided by the uncached-input rate. Cite the source. Leave unknown models excluded until reviewed. Update the README and tests. Never change old weights in place. A revised weighting for an existing model needs a version and a migration plan.
3. Test exact selection, a mixed-model session, private round trips, model-specific totals, author paths, cross-model isolation and the original v1 fixtures. Switch `DEFAULT_MODEL` only when ready. Keep `V1_MODEL` fixed and maintain the old registry entries. Rerun the tests and community report before opening a PR.

A default change starts a new series. Never infer a week-over-week price change by comparing model A with model B. Each model is a separate comparison in the multiple-testing correction.

## From events to measurements

- Scan active and archived JSONL sessions, including subagents. Read the turn model, recorded speed, token-count events and primary/secondary rate limits. Use the logged plan label. Treat absent speed as standard subject to contributor confirmation. An unknown model is excluded. The collector cannot recover all usage outside Codex.
- Count the last call when the cumulative total changes. This avoids adding the inherited total of a fork. Count repeated totals only as meter readings. A hash of session identity, time, cumulative values and event type deduplicates copies locally. Private exports retain these keys. A mismatch warning can mean missing history.
- Select counters by duration (10,080 or 300 minutes). Split on plan or expiry changes, allowing 20 seconds of expiry jitter. Use a one-day lookback for the opening balance. With no previous reading, use zero near a recorded window opening (within 30 minutes) or if the first reading is zero. Otherwise skip the first ten-minute bin and use its balance as the starting point.
- Take the highest account reading in each observed ten minutes, within a window. Count the increase from the prior high, ignoring stale lower values. Retain eligible calls even if the percentage is flat. Flag increases without matching calls and leave them out. The tool cannot tell whether a matched increase also includes unobserved work.
- Exclude automated approval reviewer tokens as an assumption. Join activity on other models or nonstandard speeds with gaps up to an hour and exclude the whole span plus one ten-minute bin either side. Remove corresponding points and tokens together. Exclude unpaired target-model measurements and the surrounding bins. Nonzero cache writes and invalid token subsets are unsupported. Check input warnings before submission.
- Private reports split days at resets. The chart marks window changes. Inferred openings use expiry minus duration. A full-limit extrapolation assumes the same rate throughout. Small changes may be hidden by whole-number rounding, reporting delays and missing observations. Per-day chart results can differ from a hand-grouped chart.

## Uncertainty and checks

For personal rates, draw 20,000 samples with replacement in circular blocks of six consecutive observed ten-minute readings within each retained stretch, truncating the last block as needed. Keep calls, counter increases and time labels together. Six readings may span gaps in activity. Recompute each rate and ratio per draw and use the 2.5th and 97.5th percentiles. Suppress rate intervals for at most six readings, degenerate draws or too many undefined results. Short stretches contribute little or no resampled variation. Fixed pseudorandom draws make repeats reproducible for fixed inputs and code.

The sensitivity check halves and doubles the cache and output weights separately. When multiple windows support it, fit each candidate rate through zero on rolling 12-reading totals from the other windows. Predict the held-out window and report root mean squared error in percentage points. The sums overlap and are used for prediction checks only.

Working hours mean weekdays 09:00–17:00 in London or any continental US zone from Eastern through Pacific, with local daylight saving. The combined comparison counts the overlap once. The comparison is exploratory. It measures neither server load nor causation. Personal confidence intervals capture variation in the observed sample. Incomplete coverage, weighting error and long-term changes remain sources of uncertainty.

## Public measurements

Each contribution covers a completed Monday–Sunday GMT week. The v2 filename is `submissions/YYYY-MM-DD/<participant>.<model>.json`. The participant key is the first 24 hex characters of SHA-256 of the UTF-8 string `codex-observatory-v1/` followed by the public numeric GitHub author ID in decimal. Public GitHub activity links contributions to an account.

The JSON contains numeric schema version 2, the exact selected model, standard speed, the Monday date and the list of spans. The validator checks the model against the registry and the filename. A participant can submit different models in one week, each in a separate PR. Relabelling the same spans is rejected.

Original v1 submissions used `<participant>.json` with a fixed GPT-6.3 Astra model. They remain readable, retain that identity, and count toward the same one-file-per-model-and-week limit. Private v1 device exports also belong exclusively to GPT-6.3 Astra. Private v2 exports record the selected model in both the header and events. A mismatch stops the import. Regenerate from the source device for a different model.

Within a week, aggregate each plan and counter by GMT day, reset window and uninterrupted retained stretch. Each span contains the day number (Monday is 0), plan, meter, window ordinal starting at 1, opening and closing percentages, calls, uncached input, cache reads and output. A new ordinal can indicate an early reset. Omitted activity can leave gaps between spans. There are no precise times, unstructured comments, local names or session keys. The repository can reweight these totals but cannot reconstruct private ten-minute confidence intervals or time-of-day analyses.

## When to call a change meaningful

Version 2 retains the original screening thresholds. They are not a guarantee of statistical power.

1. Use completed GMT calendar weeks. Within the same model, plan and meter require at least 20 observed points across two or more days with movement in **each** week. At 20 points, one point is 5% of the denominator. Multiple gaps can increase the error. Smaller records are labelled thin and excluded from trend estimates.
2. Show the weekly median, then separately compare only people present in both adjacent weeks. For each, compute 100 × (new rate / previous rate − 1). Use the median of those paired changes. A prolific contributor has one vote, just like everyone else. A negative result means fewer weighted tokens per point.
3. Require at least 10 pairs. Resample the paired changes by person 20,000 times to form a pointwise 95% interval for the median. Also run a two-sided exact sign test on the nonzero changes. Apply Holm's correction across eligible model, plan, meter and week comparisons in the current report.
4. Flag a **signal** when the absolute median change is at least 10%, the interval excludes zero and the adjusted p-value is at most 0.05. Ten percent is a practical threshold chosen for this project. The interval need not lie entirely beyond 10%. Confirm signals in fresh data before drawing conclusions.

A changing contributor mix can move the weekly median without a paired signal. Contributors are volunteers, accounts need not correspond to independent people, and repeated monitoring across future reports adds opportunities for false alarms. The correction applies within a single report. The procedure cannot identify a change to a provider's policy or distinguish it from a correlated change in workloads or data collection.

## Maintainer review

1. Confirm a measurement PR adds one generated JSON file. Never request raw sessions. The Verify job checks the proposed merge blob with code from the trusted base. It checks the author key, completed calendar week, byte size, canonical encoding, allowed fields, integer bounds, dates, order, counter movement, resets and duplicate spans. It rejects mixed code and data changes. Inspect diffs before approving any first-time contributor workflow.
2. Read the per-meter coverage summary in the job log. Review implausible rates, missing devices, multiple accounts, speed assumptions, mixed-model use and conflicts with existing submissions. With at least five eligible historical records, rates outside half to twice their median get a review note. This is a prompt for investigation, not an automatic exclusion.
3. Only the maintainer merges reviewed data. Validation cannot prove the underlying logs were genuine or complete. A repeated set of spans, even under another week or account, is blocked. Near-duplicates and multiple identities still need judgement.
4. Refresh the local main branch and run `python3 observatory.py community`. Report eligible counts, matched counts and uncertainty. Keep private data and personal publications outside Git. Record the repository revision alongside any analysis you release.
