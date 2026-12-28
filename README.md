# misclosure record

Does a scientific model server return the same values as a direct calculation with the model? This repository records the answer for specified cases, software versions and execution environments.

[misclosure](https://github.com/ldocallaghan/misclosure) calls each server through the Model Context Protocol (MCP) and compares selected outputs with a reference calculated in the same environment. The record preserves the results of repeated runs, including discrepancies and interruptions.

[View the results](https://ldocallaghan.github.io/misclosure-record/) · [Browse the records](records/) · [Read the methods](DESIGN.md) · [Inspect scheduled runs](https://github.com/ldocallaghan/misclosure-record/actions/workflows/record.yml)

## What is tested

An **entry** specifies a server and a set of cases. A **track** specifies how to select the server revision for each run. Each track gets a fresh Python environment.

| Entry | Cases and quantities checked | Tracks |
| --- | --- | --- |
| [kite-mcp](entries/kite-mcp.yaml) | Twelve KITE cases covering trade scenarios, solver outcomes, warnings, table names and numerical results | `pinned` |
| [PowerMCP with pandapower](entries/powermcp-pandapower.yaml) | AC power flow on the 9- and 14-bus networks. Checks include convergence, bus voltages, branch flows and transformer loading. | `release`, `main` |
| [PowerMCP with PyPSA](entries/powermcp-pypsa.yaml) | A three-bus network. Checks cover network properties, power flow and three-snapshot optimisation with HiGHS. | `release`, `main` |

The `release` track selects the version reported by PyPI. The `main` track follows the repository's default branch. The `pinned` track uses fixed source revisions. Dependencies can change between runs on all three tracks. The separate [pypsa-mcp entry](entries/pypsamcp.yaml) is on hold.

## Reading a record

Start with `valid` and `complete`. Then inspect the counts and the software versions. A successful GitHub Actions run can publish a record in any of the following states.

| Status | Interpretation |
| --- | --- |
| Invalid | The run lacked a passing control check (the canary). The page suppresses comparison counts for the run. |
| Incomplete | The canary passed, but the track failed to finish every expected case or supply an acceptable record. Read `stage` and `stage_error`. |
| Exact agreement | Every case finished, every comparison matched exactly and there were no other failures or failed calls. |
| Non-exact comparisons or failures | Every case finished. At least one value matched only within tolerance or differed, or the report recorded a structural, client or tool-call failure. |

The page shows the latest record for each track and the last 60 UTC days. Select a dated cell to open its JSON file. The cell describes the last run that day. A mark above the cell indicates more than one status that day. A mark below it indicates a change in the server or selected package versions between consecutive complete records. An empty outline indicates a gap after the first observation.

### Examples from the archive

| Record | Result | Interpretation |
| --- | --- | --- |
| [KITE, 27 December 2026](records/kite-mcp/pinned/20261227T212936Z.json) | 17,936 of 17,936 comparisons matched exactly | The total includes 17,466 table cells, 110 scalars and 360 other checks. The `get_table` tool accounts for 17,394 of the cells. |
| [PyPSA release, 18 December 2026](records/powermcp-pypsa/release/20261218T111547Z.json) | 51 of 55 matched exactly | All three cases finished. The [case report](https://github.com/ldocallaghan/misclosure/blob/036479f3df40444fef993b4e660fb1eadabb844b/examples/powermcp-pypsa/README.md) describes the four type differences for the same release. The structured response carried `null` for both generators' infinite `p_nom_max` and NaN `p_set` values. |
| [PyPSA main, 18 December 2026](records/powermcp-pypsa/main/20261218T111543Z.json) | 55 of 55 matched exactly | The development revision matched the reference on all three cases, including the four non-finite values. |
| [PyPSA release, 19 December 2026](records/powermcp-pypsa/release/20261219T104410Z.json) | Zero of three cases completed | The setup step could not locate the network path in the response. The run yielded no numerical comparison. |
| [pandapower release, 27 December 2026](records/powermcp-pandapower/release/20261227T212802Z.json) | Two of two comparisons matched, with 463 missing fields | The two successful checks covered expected absences. The missing fields prevented the numerical comparisons. |

The change in response structure on 19 December affected both PowerMCP servers. The [methods](DESIGN.md#powermcp-response-structure) describe the diagnosis and the selector changes. The archive retains the original observations.

## Scope and limitations

The reference uses the same model implementation as the server. Agreement tests the path from the case inputs through the server to the returned values. A shared error in the model or the inputs can survive every comparison.

The cases cover specific tools, quantities and inputs. A discrepancy can arise in the model setup, persistence, serialisation, client or comparison procedure. Establishing its cause requires the underlying case and software versions. These runs provide no independent validation of physical predictions, language-model answers or server security.

## Reproducing a result

For a citation, give the record path, UTC timestamp and repository revision containing the file. The `run_id` identifies the Actions run and attempt. The `record_commit` identifies the code used to collect the result. It usually precedes the commit that added the JSON file.

To inspect the archive locally, use Git, [uv](https://docs.astral.sh/uv/) and Python 3.12 or later. These commands build the page from the stored observations without starting a server.

```bash
uv sync --locked
uv run --locked python -m misclosure_record plan
uv run --locked python -m misclosure_record build-page --records records --out site
```

Open `site/index.html`. To repeat an experiment, use the [local run instructions](DESIGN.md#running-the-experiments) and compare the resulting inventory with the original. A fresh installation can resolve different dependencies.

## Tests and maintenance

The test suite requires Node.js for the browser logic. Set `NODE` to the executable path if it is outside `PATH`.

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
uv run --locked python tests/rule_removal.py
```

The last command removes individual safeguards in a temporary copy and checks that the tests detect each removal. [Tests](.github/workflows/tests.yml) also checks the workflows and scans Git history.

The [Record workflow](.github/workflows/record.yml) has three daily opportunities to collect a complete set. See [schedule and recovery](DESIGN.md#schedule-and-recovery) for troubleshooting and [adding an entry](DESIGN.md#adding-an-entry) for the configuration rules.

For a problem report, include the record URL, run ID and affected case or stage. [Open an issue](https://github.com/ldocallaghan/misclosure-record/issues).

## Licence

[Apache License 2.0](LICENSE)
