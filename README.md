# Codex Usage Observatory

How many GPT-6.3 Astra tokens does 1% of a weekly Codex limit cover? Does that change after a reset, during working hours, or from week to week?

Run a private report first. It reads local Codex logs and shows raw and weighted token counts, weekly and five-hour limits, reset periods, confidence intervals and a daily chart. Sharing a completed week is optional. The project is independent of OpenAI.

## Ask a coding agent

Copy this into an agent with access to the computer where you use Codex.

> Use https://github.com/Caldwell-41/codex-usage-observatory and follow its AGENTS.md. Analyse my last 21 days locally, then prepare my last completed GMT week for the community. Check device coverage and speed with me. Show me exactly what would become public. Once I confirm, submit that file in a GitHub pull request, give me the link and leave merging to the maintainer.

For a private report only, ask the agent to stop after analysis. You can use a different date range. No GitHub account is needed to analyse your own logs.

## Run it yourself

You need Git and Python 3.10 or newer. Python 3.14+ can read Zstandard archives without extra packages. On Windows use `py -3` in place of `python3`. You can also download the [source ZIP](https://github.com/Caldwell-41/codex-usage-observatory/archive/refs/heads/main.zip), unzip it and open a terminal in that folder.

```sh
git clone https://github.com/Caldwell-41/codex-usage-observatory.git
cd codex-usage-observatory
python3 observatory.py analyse --days 21
```

The terminal prints the report and its location. Open `report.md` in the new report folder under `~/.codex-usage-observatory/`. The linked SVG charts open in a browser. Reports stay outside the source folder. Each run gets a new folder.

- **Raw per 1%** counts every input and output token once. Lots of reused context can make this very large.
- **Weighted per 1%** counts one cache read as 0.05 uncached input tokens and one output token as five. This makes different workloads easier to compare. Higher means more weighted tokens for the same percentage of the meter.
- **Coverage** matters. Look at calls, points used, excluded activity and missing inputs before comparing numbers. A small sample can swing widely. An interval describes uncertainty within those logs.
- **No data?** Check `CODEX_HOME` or use `--home /path/to/.codex`. The tool needs matching local token counts and percentage readings. Other models, nonstandard speeds and unsupported plans are excluded. A speed that is absent from the log is assumed standard. Verify that assumption before sharing.

For a date range use `--start YYYY-MM-DD --end YYYY-MM-DD` instead of `--days 21`. The end is exclusive. Times default to GMT. Use `python3 observatory.py analyse --help` for options. If time zones or compressed logs are unavailable, install `tzdata` or `zstandard` respectively in a virtual environment, then rerun.

### If you use more than one computer

Run the following on each additional computer for the same account. Cover the whole analysis period, including the day before it.

```sh
python3 observatory.py export --days 30
```

Transfer the resulting file privately to the main computer. It contains exact times and local deduplication keys. **Never post a device export.** Use its path on every analysis and preparation run. Repeat `--include` for more files.

```sh
python3 observatory.py analyse --days 21 --include /path/to/device.jsonl
python3 observatory.py prepare --include /path/to/device.jsonl
```

The collector merges overlapping activity on the account timeline and ignores duplicate copies. Only combine inputs from the same account. If you use multiple accounts in one log directory, cloud tasks or unrecorded ChatGPT activity, the meter can include work the collector cannot see. Keep the results private if coverage is uncertain.

## Contribute one week

**A contribution is public and linked to your GitHub account.** The data includes the week, active days, plan, speed, meter, reset sequence, opening and closing percentages, call counts and token totals for each retained span. This can reveal work patterns. Public contributions can persist in forks and Git history.

The submission has no prompts, replies, file paths, computer names, exact times or Codex identifiers. A stable filename derived from your public GitHub numeric ID links your weeks. Anyone can reproduce it. Only the explicit publication step sends data.

1. Prepare the most recent **completed** Monday–Sunday GMT week. Use `--week YYYY-MM-DD` with an earlier Monday to choose another week. Supply any extra device files as above.
2. Review the exact JSON and the coverage summary. Confirm all computers are covered, one account is represented, and Astra ran at standard speed. Regenerate questionable data from the source logs. If you need a fresh output location use `--out` with a directory outside the checkout.
3. Replace `PATH_TO_CANDIDATE` with the printed path. The preview runs entirely locally.

```sh
python3 observatory.py prepare
python3 observatory.py submit "PATH_TO_CANDIDATE"
```

4. To publish the reviewed file, install [GitHub CLI](https://cli.github.com/) and sign in to GitHub.com. This command creates or reuses a fork, creates a new branch and opens one pull request. It uses the GitHub API and your GitHub no-reply email, without staging your working files.

```sh
gh auth login --hostname github.com
python3 observatory.py submit "PATH_TO_CANDIDATE" --publish --confirm-coverage
```

5. Open the returned link. The maintainer reviews the **Verify** check and decides whether to merge. There is one contribution per GitHub account per GMT week, covering both meters if present. Keep code changes in separate PRs. Please never attach raw logs to a PR or issue.

## Compare weeks

In a clean clone, run `git pull --ff-only` to retrieve newly accepted data. Then run the community report.

```sh
python3 observatory.py community
```

To combine accepted submissions with your local results privately, supply a report folder from `analyse` and your numeric GitHub ID (available from `gh api user --jq .id`). Only completed calendar weeks entirely within the analysed range are eligible. If a week is already public under that ID, it is counted just once.

```sh
python3 observatory.py community --personal "PATH_TO_REPORT_FOLDER" --github-id YOUR_NUMERIC_ID
```

The report compares each contributor with themselves. A signal needs at least 10 matched contributors, a median change of at least 10%, a 95% interval excluding zero and a consistency test that accounts for the comparisons made. Smaller samples remain exploratory. An empty repository has no trend.

Read [the methods and review guide](METHODS.md) for exclusions, confidence intervals, public fields and the limits of self-reported evidence. Run `python3 -m unittest discover -s tests -v` to test with synthetic sessions. The tests do not read your Codex home.
