# Methods and operation

The unit of observation is one entry on one track in one run. A record describes the outcome of that experiment, the environment in which it ran and the control check shared by the run. The [reading guide](README.md#reading-a-record) gives worked examples.

## Experimental design

[record.yaml](record.yaml) specifies the misclosure revision. The runner checks out that revision for the comparison software, case definitions and reference programmes. The [entries](entries/) specify the server, Python version, extra packages, environment variables and setup commands. Each track resolves its own environment.

| Track | Server selection | Source of variation |
| --- | --- | --- |
| `release` | Install the exact version returned by the PyPI metadata endpoint. | New releases and changes in dependency resolution |
| `main` | Resolve the default branch's HEAD and install that commit. | Changes in the development branch and dependencies |
| `pinned` | Check out the specified commit and run the entry's setup commands. | Toolchain, runtime and dependency changes |

The server and reference run in the same environment. They can still differ in how they construct, store and reload the model. The cases define the inputs, the calls and the quantities to compare.

- [KITE](https://github.com/ldocallaghan/misclosure/blob/036479f3df40444fef993b4e660fb1eadabb844b/examples/kite/cases.yaml) compares results from kite-mcp with a direct R calculation. The cases include scenarios that exercise error handling. The [entry](entries/kite-mcp.yaml) specifies the Rust server revision and the KITE revision installed by [setup/kite-r.R](setup/kite-r.R).
- [pandapower](https://github.com/ldocallaghan/misclosure/tree/036479f3df40444fef993b4e660fb1eadabb844b/examples/powermcp-pandapower) calculates the reference on the network objects and writes JSON files for the server to load. Repeated power-flow calls retrieve selected bus, line and transformer results.
- [PyPSA](https://github.com/ldocallaghan/misclosure/tree/036479f3df40444fef993b4e660fb1eadabb844b/examples/powermcp-pypsa) builds the reference in memory. PowerMCP saves and reloads the network through NetCDF. Both calculations use the same optimisation settings, including one HiGHS thread.

### PowerMCP response structure

The [18 December release record](records/powermcp-pypsa/release/20261218T111547Z.json) used MCP 2.3.0. The [19 December record](records/powermcp-pypsa/release/20261219T104410Z.json) used MCP 2.4.0 with the same PowerMCP release and misclosure revision. The inventories show several dependency changes. The first failing case reported `result does not exist`.

With MCP 2.4.1 and protocol version 2026-07-28, the server returned dictionary fields directly in the structured response. The pinned cases expected an enclosing `result` object. PyPSA needed that object to obtain a saved network path. The pandapower cases looked for fields under the same object and reported missing values.

The [PowerMCP setup step](setup/powermcp.py) updates the selectors in the track's temporary checkout. For example, `pf_net.result.network_file` becomes `pf_net.network_file` and `result.results.converged` becomes `results.converged`. The inputs, reference calculations and comparison rules retain their original definitions. Both PowerMCP entries require MCP 2.4 or later within major version 2. The resolver still selects the installed version.

A local check with Python 3.14.4, MCP 2.4.1, PyPSA 1.2.4 and pandapower 3.5.6 reproduced the PyPSA interruption with the original selectors. With the revised selectors, the following cases completed on Windows.

| PowerMCP source | PyPSA | pandapower |
| --- | --- | --- |
| PyPI 0.5.1 | 51 of 55 exact, four type differences | 465 of 465 exact |
| [Development revision c696ed3](https://github.com/Power-Agent/PowerMCP/commit/c696ed3598fed90745877f0ff78741b0485a9da8) | 55 of 55 exact | 465 of 465 exact |

These checks establish the effect of the selector change in the tested environments. The scheduled results depend on the versions resolved on each run. Historical JSON files retain their original counts and status.

## Counting comparisons

The [runner](misclosure_record/runner.py) reads misclosure's `conformance.json`. A case counts as completed when the report contains its ID and the case has no terminating error. A failed check or tool call can occur in a completed case. A terminating setup error makes the track incomplete.

For a complete report, the following identities apply.

```text
values_compared = table_cells + scalars + other_checks
values_equal    = values_compared - values_within_tolerance
                  - value failures - type failures - json_precision failures
```

The first identity describes what the cases counted. The second derives exact agreement from the reported totals. For numeric comparisons, exact agreement uses the representation checked by misclosure. The total also includes equality, presence and key checks. A comparison accepted within a declared tolerance has its own count.

| Field | Interpretation |
| --- | --- |
| `table_cells_by_call` | Table cells grouped by tool. A tool can also contribute scalars or other checks. |
| `values_not_equal` | Compared values with a difference in value, type or JSON precision. Each such failure accounts for one comparison. |
| `other_failures` | Missing, extra or duplicate data and client-side discrepancies. These counts can exceed the number of comparisons. |
| `calls_failed`, `first_failed_call` | Tool-call failures reported by misclosure and the location and message of the first one. A case-level error is recorded separately. |

The archive stores aggregate counts. For individual differences, inspect the conformance report from a repeat run. Successful setup calls may be absent from the report, so the record provides no total call count.

## Control check

The [canary](misclosure_record/canary.py) runs the pinned misclosure test server against two case files.

1. `tests/fixtures/faults.yaml` introduces a one-unit error in the last place in `grow_faulty` and writes doubles with 15 significant digits in `grow_short_json`. The [expected signatures](canary/expected.yaml) identify 31 failures by case, kind and location.
2. `examples/testserver/cases.yaml` checks the unmodified `grow` tool. All control checks must pass.

The set of observed signatures must match the expected set. The assembler also checks the run ID. A missing, rejected or failed canary invalidates every track record from that run. Invalidity takes precedence over completeness when the page assigns a status.

The control establishes that these faults were detected in the test server. It provides limited evidence about the comparison procedure. Each track still needs its own case and environment checks.

## Collection and provenance

The [Record workflow](.github/workflows/record.yml) runs on Ubuntu 24.04. Each action is pinned to a commit. The jobs use separate permissions.

| Job | Responsibility |
| --- | --- |
| `plan` | Validate entries, construct the matrix and decide whether the run is due. |
| `canary` | Run the control check and upload its result. |
| `track` | Resolve the server, install the environment, run the cases and upload the record and available inventory. Each track runs in its own job. |
| `commit` | Validate artefacts, apply the canary verdict, append the records and push to `main`. |
| `pages` | Build from the committed archive and deploy to GitHub Pages. |

The first three jobs have read-only repository access, receive no repository secrets and discard checkout credentials. The write job runs the repository's [assembler](misclosure_record/assemble.py) without installing server packages. It validates untrusted artefacts against the [schema](misclosure_record/schema.py), checks the entry, track and run ID, verifies inventory hashes and serialises the accepted data again.

A server can influence its own job's output before upload. Schema validation establishes the format and consistency of the submitted data. Independent repetition is the check on the scientific content.

| Location | Contents |
| --- | --- |
| `records/<entry>/<track>/<timestamp>.json` | One track observation, with UTC timestamp, server revision, Python and selected package versions, tool versions where available, and the misclosure and collector revisions |
| `records/canary/<timestamp>.json` | Control outcome for the run identified by `run_id` |
| `records/inventory/<sha256>.txt` | Sorted Python package inventory, stored once per distinct byte sequence. The misclosure entry identifies its source revision. |

The assembler creates new files exclusively. A missing or rejected track artefact produces an incomplete record at stage `collect`. Earlier stages identify failures in `misclosure`, `resolve`, `environment`, `setup`, `install`, `inventory`, `conform` or `report`. The repository retains the records. Actions artefacts have a seven-day retention setting.

The [page builder](misclosure_record/page.py) uses the configured entries and stored observations. It escapes record text and embeds the daily history for the [browser script](page/app.js). The browser uses its current UTC date to draw gaps even when the last deployment is old. The *same status since* date marks the start of the latest sequence of records in that category. Counts and versions can vary within a category.

## Schedule and recovery

The workflow requests starts at **05:17, 11:17 and 17:17 UTC**. GitHub can delay or drop a scheduled start. The [guard](misclosure_record/guard.py) checks the newest record for each active track on the current UTC date. If all are complete and valid, the scheduled run ends after planning. Otherwise all tracks run again. A complete record with discrepancies satisfies the guard.

A manual dispatch runs the whole experiment. Use the default branch for a production dispatch. The commit job pushes to `main` and the page job publishes the resulting archive.

| Observation | Where to investigate |
| --- | --- |
| The workflow succeeded but a track is incomplete or invalid | Read the Actions summary and the JSON record. Check `stage_error` or the matching canary. The workflow can successfully publish a failed experiment. |
| A later slot ran the full matrix | Inspect the preceding records for an incomplete or invalid track, a missing day or an unreadable record. |
| The Actions run failed | Inspect the first failed job. Check whether the commit reached `main` before retrying. A deployment failure can leave the archive ahead of the page. |
| No scheduled runs appear | Check the workflow's enabled state and GitHub's [schedule rules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule). Public repositories can have schedules disabled after 60 days without activity. |

From an authenticated checkout, inspect recent runs and the failed steps of a selected run.

```bash
gh run list --workflow record.yml --limit 10
gh run view RUN_ID --log-failed
```

To re-enable a disabled schedule, use `gh workflow enable record.yml`. To collect a new observation immediately, use `gh workflow run record.yml --ref main`.

## Running the experiments

Use a Linux environment with Git and uv. The runner expects the POSIX virtual environment layout. The full run also needs R 4.6.2, Rust and Cargo for kite-mcp. The setup commands install and execute third-party software. Use a disposable environment without credentials.

Run from the root of a clean checkout. Use a separate output directory for local observations.

```bash
uv sync --locked
uv run --locked python -m misclosure_record local --records local/records --work local/work
uv run --locked python -m misclosure_record build-page --records local/records --out local/site
```

Set `MISCLOSURE_SOURCE` to a local clone or a URL to change the clone source. It must contain the commit in `record.yaml`. The run directory under `local/work` contains the track reports and server logs.

For a single track, use `run-track` with a fresh work directory. Its output is a track artefact before the canary stamp and assembly.

```bash
uv run --locked python -m misclosure_record run-track \
  --entry powermcp-pypsa --track release --run-id local-pypsa \
  --work local/pypsa-work --out local/pypsa-out
```

For a historical comparison, check out the collector revision in `record_commit` and recover the original server revision and inventory. The normal `release` and `main` commands resolve current sources. To repeat a historical installation, specify the recorded server revision and dependency versions in a separate environment. Compare Python, toolchain and package versions before interpreting any change. An inventory records installed packages and does not guarantee identical binaries or system libraries.

## Adding an entry

1. Add the reference programme and cases to misclosure. Set `record.yaml` to the full commit containing them. When changing that revision, review the control results against [the expected signatures](canary/expected.yaml).
2. Add `entries/<id>.yaml` using an [existing entry](entries/powermcp-pypsa.yaml) as a template. Match the filename to the ID. Specify the GitHub repository, case path, Python version, tracks and packages whose versions the page should display.
3. For a repository owned by another account, include `told` with the issue or pull request in that repository where its maintainers were informed. The configuration loader checks the URL and repository identity.
4. Use `held: true` to validate an entry while excluding it from the plan and page. Remove that line to activate the entry.
5. Check the plan, run the [tests](README.md#tests-and-maintenance) and inspect a local record and its conformance report before enabling scheduled collection.
