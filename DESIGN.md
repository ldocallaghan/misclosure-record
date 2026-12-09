# Design

Each decision below has its reason.

## Two tracks

`release` installs the newest version on PyPI, which is what `pip install` gives a user that day. `main` installs the head of the default branch, which shows a fix before it is released. Both resolve every other package fresh, so a record moves when a dependency moves even when the server's own code does not. An entry may have one track. An entry with `held: true` is checked and then left out of the plan, the records and the page, until the line is removed. kite-mcp has one, `pinned`, at the commits misclosure's own CI uses.

Each entry names its Python: the highest version the project declares or tests. Records state the exact version installed.

## The canary

A record that says "every value equal" needs the same run to show that misclosure still reports a known fault. Each run runs misclosure's test server from `tests/fixtures/faults.yaml`, at the misclosure commit the tracks use. Its tools `grow_faulty` and `grow_short_json` give 31 known failures: one value 1 ulp off, and 30 doubles written with 15 significant digits. The canary holds when misclosure reports exactly those failures and no others, and the tool `grow` passes `examples/testserver/cases.yaml`. The list in `canary/expected.yaml` was written from a run, and is written again when `record.yaml` moves misclosure to another commit.

If the canary does not hold, does not run, or its file is from another run, every record of the run is marked invalid. The page then shows no counts for that run.

## The split of jobs

A track job installs and runs code from repositories this record does not control. So:

- the `plan`, `canary` and `track` jobs have `contents: read` and no other permission, reference no secret, and check out with `persist-credentials: false`, so no token is left in `.git/config`;
- each track job uploads `record.json` and `inventory.txt` as an artefact;
- the `commit` job has `contents: write` and runs no server code. It reads each artefact as untrusted text: a size limit, then JSON without `NaN` or `Infinity`, then an exact set of keys, a type and a range or pattern for each value, a length limit on each string, and no control characters. The counts of a complete record must add up. It then writes the checked values again with `json.dumps`; it never copies the file;
- the `pages` job builds the page from `records/` and escapes every string. The data for the strips is embedded as JSON with `<`, `>` and `&` escaped. The page sets a Content Security Policy of `default-src 'none'`, with scripts and styles from its own origin only.

A track job can still write a record that is false about its own run. The split stops a server from changing other records, the page, the workflows or the repository's history, and from reading a secret. It does not stop a server's code from changing the record of its own track before the upload. Nothing within the same job can stop that, and the design accepts the limit. Anyone can repeat a track on the versions its record lists.

## Complete or not complete

A record is complete only when misclosure wrote its report and every case in the case file is in it with no case stopped early. Each stage that can fail has a name: `misclosure`, `resolve`, `environment`, `setup`, `install`, `inventory`, `conform`, `report`, and `collect` for a track whose artefact is missing or rejected. The commit job writes a record that is not complete for every expected track without an accepted artefact, so a failed job leaves a record of its failure.

Tool calls that fail do not make a run incomplete. They are a result, and the record counts them.

## What a record holds

See the README for the fields. Two choices need a reason:

- **Values compared** is misclosure's total over three kinds of value: table cells, scalars, and other checks (equality, presence, and the keys of a table or object). The record keeps each kind, and the table cells by tool, so the page can say what its figure counts. For kite-mcp this total is larger than the 17,394 table cells that misclosure's own CI checks through `get_table`: the record also counts the cells from `run_scenario`, the scalars of each run's info block, and the other checks.
- **Values equal** is not a figure misclosure prints. The record takes it as values compared, less values within a declared tolerance, less failures of kind `value`, `type` and `json_precision`. misclosure counts each compared value once and gives each of those failures for one compared value. Other kinds (`missing`, `extra`, `duplicate`, `client`) are counted apart, because they do not stand for one compared value. Tool call failures are counted from failures of kind `error`. misclosure's report leaves out the setup steps when they have no failure, so the record does not give a total of calls.
- **The full package list** is stored once per distinct list, in `records/inventory/<sha256>.txt`, and each record holds the hash. The misclosure line in the list names the repository and commit from `record.yaml`, because misclosure is installed from a local clone.

## Gaps

The page does not decide which days had a run. The builder embeds the newest record of each day, and the reader's browser draws the last 60 days ending on its own date. A day without a record, after the track's first record, is a gap, even when the workflow has stopped and the page has not been built since. A day before the track's first record is drawn as before the first record, so a new track does not look like one that stopped. The page also states the time of the newest record, and how many days before today it was.

## A change of versions

The builder compares each record with the one before it on the same track: the server's version or commit, and each package named in the entry. When any differ, the day is marked and the cell's title lists the change. The full list is in the inventory file, by hash.

## How long records are kept

Records are kept for good. In the two local runs of 9 December 2026 a record file was 1,433 bytes on average and an inventory 1,685 bytes, and an inventory is stored once until its list changes. Seven tracks a day for a year would be 2,555 records, about 3.7 MB at that size. GitHub recommends source repositories of at most 1 GB and published sites of at most 1 GB ([limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)). The page shows 60 days; the files hold the rest.

Artefacts are kept for 7 days (`retention-days: 7`). Their contents are in the commit.

## The schedule

The workflow runs at 05:17 UTC. GitHub's documentation says the `schedule` event "can be delayed during periods of high loads" and that "High load times include the start of every hour" ([events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)). A run that is delayed past midnight UTC, or dropped, shows as a gap.

### Scheduled workflows and 60 days without activity

The same page says: "In a public repository, scheduled workflows are automatically disabled when no repository activity has occurred in 60 days." The page on [disabling and enabling a workflow](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows) says the same, and that `gh workflow enable` turns it on again.

GitHub's documentation does not define repository activity for this rule, and does not say whether commits pushed by a workflow with `GITHUB_TOKEN` count. It does say that events triggered by `GITHUB_TOKEN`, other than `workflow_dispatch` and `repository_dispatch`, "do not create workflow runs" ([events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)). So the record's own daily commits cannot be counted on to keep the schedule on.

What the design does:

- if the schedule is turned off, no record is written, and every page view shows the gap from the reader's date, with the age of the newest record;
- the README gives the command to turn it on again;
- any commit or merge to the repository by its owner within each 60 days is activity of the kind the documentation names, but this is not checked by the workflow.

## Cost

GitHub's documentation says "The use of standard GitHub-hosted runners is free" in public repositories, and for GitHub Pages ([billing for GitHub Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions)). GitHub Free includes "GitHub Pages in public repositories" ([GitHub's plans](https://docs.github.com/en/get-started/learning-about-github/githubs-plans)). The workflows use `ubuntu-24.04`, a standard runner. Nothing in this design is paid for.

## Versions

Each action is pinned to a commit, with its release in a comment. misclosure is pinned to a commit in `record.yaml`. The servers and their dependencies are not pinned: following them is the purpose of the record.
