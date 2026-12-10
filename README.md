# misclosure record

A daily record of [misclosure](https://github.com/ldocallaghan/misclosure) runs against MCP servers of scientific models.

Each day, each server is installed in a fresh environment, as a user would install it that day. misclosure then compares every number the server returns with a direct run of the model behind it, bit for bit. Each run adds one record file per track to `records/`, and the page is built from those files alone.

## What it checks

For each entry, misclosure's cases for that server run against the reference the same cases make from the model, in the same environment. A record holds:

- the date and time in UTC, the entry and the track;
- the server's version or commit, the Python version, the versions of the packages named in the entry, and the SHA-256 of the full package list, which is stored in `records/inventory/`;
- the cases run, of the cases expected;
- the values compared, and what they are: table cells, with the number from each tool, scalars, and other checks (equality, presence, and the keys of a table or object);
- the values equal bit for bit, the values within a declared tolerance, and the values not equal by kind (`value`, `type`, `json_precision`);
- other failures by kind (`missing`, `extra`, `duplicate`, `client`);
- the tool calls that failed, with the first one's error text;
- whether the run is complete, and if it is not, the stage that failed;
- the misclosure version and commit, and the commit of this repository;
- whether the run's canary held.

Every count comes from misclosure's `conformance.json`. Values compared is misclosure's total of all three kinds, so it is larger than a count of table cells alone. Values equal is values compared, less values within a tolerance, less failures of kind `value`, `type` and `json_precision`. Each failure of those kinds is one compared value.

## How a run works

The workflow `.github/workflows/record.yml` runs on a schedule at 05:17, 11:17 and 17:17 UTC each day, and by hand from the Actions tab. GitHub may drop a scheduled start, so a scheduled run ends after `plan` when every track already has a complete and valid record dated that day; a run by hand always runs in full.

1. `plan` reads `entries/` and lists the tracks. It stops if an entry is refused.
2. `canary` runs misclosure's own test server (see below).
3. `track` runs once per track, each in its own job:
   - clones misclosure at the commit in `record.yaml`;
   - finds the server's version: the newest release on PyPI for `release`, the head of the default branch for `main`, the commit in the entry for `pinned`;
   - makes a fresh environment with `uv venv` and installs the server, the packages the entry adds, and misclosure;
   - records the full package list;
   - runs `misclosure conform` on the entry's case file;
   - writes `record.json` and `inventory.txt` and uploads them as an artefact.
4. `commit` downloads the artefacts, checks each against the schema in `misclosure_record/schema.py`, marks every record with the canary's result, and commits them.
5. `pages` builds the page from `records/` and publishes it with GitHub Pages.

The `canary` and `track` jobs can read the repository and nothing else. They hold no secrets. Only `commit` can write, and it runs no server code.

A run is complete only when every case in the case file ran to its end. A track whose job failed, timed out or uploaded a file that fails the schema gets a record that is not complete, with the stage that failed.

### The canary

Each run also runs `tests/fixtures/faults.yaml` from misclosure's repository. Its server has two tools with known faults: `grow_faulty` returns one value 1 ulp away from the reference, and `grow_short_json` writes doubles with 15 significant digits. misclosure must report exactly the failures listed in `canary/expected.yaml`, and no others, and the same server's tool `grow` must pass `examples/testserver/cases.yaml`. If either does not hold, or the canary did not run, every record of that run is marked invalid.

## How to read the page

Each entry has one section per track. Each track has:

- a strip of the last 60 days, one cell per day, newest on the right. A cell shows the newest record of that day: every value equal and no call failed; values not equal or calls failed; run not complete; run invalid. A cell with an outline and no fill is a day with no record, after the track's first record. A cell with only a dotted line under it is a day before the track's first record. A bar along the bottom of a cell marks a day whose server or package versions differ from the record before. A bar along the top marks a day that also holds a record in another state, such as a run that was not complete followed by a complete one: the cell shows the newest, and its title lists every record of that day, oldest first, with its time and state. Each cell links to the file of the day's newest record.
- the newest record: its counts, the time since which every record has had the same result, and the versions installed.

Your browser works out the gaps from today's date and the list of records. A day shows as a gap even when no run has happened since, and the page states the time of the newest record and how many days ago that was.

The page shows no counts for a run that is not complete or is invalid.

## How to add an entry

1. Add the cases to misclosure, under `examples/`, and move `record.yaml` to a misclosure commit that has them.
2. Add `entries/<id>.yaml`:

```yaml
id: example-server
name: Example server
repository: https://github.com/OWNER/NAME
# needed when OWNER is not the owner in record.yaml
told: https://github.com/OWNER/NAME/issues/1
python: "3.14"
cases: examples/example-server/cases.yaml
env:
  AUDIT_PYTHON: "{python}"
versions: [example-server, mcp, numpy]
tracks:
  release:
    package: example-server
  main:
    package: example-server
```

`{python}` is the Python of the track's environment, `{work}` is its working folder, and `{root}` is this repository's folder. A `pinned` track names a `commit` and the `setup` commands that build the server.

An entry for a repository that another account owns is refused unless it has `told`. The workflow, the assembler and the page builder all refuse it.

`told` names the issue or pull request in that repository where its maintainers were first told about the cases and what they found. After that, the record publishes each day's result for the entry with no further notice to anyone.

To hold an entry, add the line `held: true` to its file. A held entry is still checked, and gets no track in the plan, no job, no record and no section on the page. To release it, delete that line.

3. Run `uv run pytest`, then a local run (below).

## Running it locally

```bash
uv sync
uv run pytest                      # NODE=/path/to/node for the page script tests
uv run python tests/rule_removal.py
MISCLOSURE_SOURCE=/path/to/misclosure \
  uv run python -m misclosure_record local --records local/records --work local/work
uv run python -m misclosure_record build-page --records local/records --out site
```

`MISCLOSURE_SOURCE` is where misclosure is cloned from; the commit is always the one in `record.yaml`. The kite-mcp entry needs R 4.6.2 and Rust. `setup/kite-r.R` installs KITE at the commit kite-mcp pins, through git and CRAN.

`tests/rule_removal.py` removes each rule of the record from a copy of the code, one at a time, and checks that a test fails.

## If the schedule stops

GitHub turns off scheduled workflows in a public repository after 60 days with no repository activity. The page then shows gaps up to the reader's date. To turn the schedule on again:

```bash
gh workflow enable record.yml
```

## What it does not check

- Whether the model is right. The reference is a direct run of the same model with the same inputs; misclosure checks that the server returns what the model computed.
- What a language model says about the numbers. misclosure has a separate scorer for that, which this record does not run.
- Security. A server is installed and run as published. The record says nothing about what else it does.
- Inputs outside the case files.
