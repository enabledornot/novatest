# novatest — Feature Reference

Reverse-engineered from source (no prior docs existed beyond the one-line README).
This describes behavior *as implemented*, including quirks and bugs, so an example
project can be built that either exercises or deliberately routes around them.

## 1. Pipeline overview

```
import/*.zip  --[importer.py]-->  code/{test_id}/{group_id}/{sub_id}/src/*
                                          |
tests/{test_id}/test_config.json --[novatest.py]--> spins up one Docker
tests/{test_id}/*.input, *.output         |          container per submission
                                          v
                              code/{test_id}/{group_id}/{sub_id}/output/
                                    result.json / result{N}.json / *.output
                                          |
                                   [novatest.py CLI]
                                          v
                              test_{test_id}_{group_id}.csv
                                          |
                                    [template.py]
                                          v
                     generated_templates/{test_id}/{group_id}/{sub}.docx
```

`code/`, `tests/`, `import/`, `templates/`, `generated_templates/`, `*.csv` are all
gitignored — real test content and student data never get committed.

## 2. Directory conventions

| Path | Purpose |
|---|---|
| `tests/{test_id}/test_config.json` | Test definition for a given assignment |
| `tests/{test_id}/{sub_test_id}.input` | stdin fixture for one test case |
| `tests/{test_id}/{sub_test_id}.output` | expected stdout fixture for one test case |
| `tests/{test_id}/{sub_test_id}.tags.json`-like: `code/.../tags.json` | per-submission extra metadata |
| `code/{test_id}/{group_id}/{sub_id}/src/` | a submission's source files (grading target) |
| `code/{test_id}/{group_id}/{sub_id}/output/` | runner results land here (bind-mounted `/test_output`) |
| `templates/{name}.docx` | docxtpl Jinja-in-Word template for grade reports |
| `generated_templates/{test_id}/{group_id}/{sub_id} ({student_name}).docx` | rendered report |

`reference` is a reserved `group_id`/`sub_id` used by `gen_ref` — a known-good
solution lives at `code/{test_id}/reference/reference/src/`.

## 3. importer.py — bulk submission unzip

```
python importer.py import {test_id} {zip_path} {java|c|python|all_files}
```

- `sys.argv[1]` ("import") is **read but never branched on** — any value works.
- `group_id` is derived from the zip's filename: `"_".join(name.split("_")[2:5])`,
  matching an LMS bulk-download naming convention.
- The zip is expected to contain one `.txt` "receipt" per student, named like
  `Keyword Submission<username>_attempt_<YYYY-MM-DD-HH-MM-SS>.txt`
  (`regex_parse_title`), whose body has `Name:`, `Date Submitted:`, and a
  `Files:` section pairing original filenames to in-zip paths
  (`parse_submission_contents`).
- Per submission, extra tags (`student name`, `submission date`, plus any
  `importer_tags` from `test_config.json`) are written to
  `code/{test_id}/{group_id}/{sub_id}/tags.json`. On re-import, **existing
  tags.json values win** over freshly parsed ones (`extra_tags | existing_tags`),
  so hand-edited tags survive re-runs.
- **`extract_mode` behavior:**
  - `java`: scans each attached file for a line containing `class` followed by
    `public static void main`; the first file found wins, is renamed
    `{ClassName}.java`, and all other `.java` files in the submission are also
    copied in.
  - `c`: scans for a line starting with `int main(`; entry file is renamed
    `program.c`; other `.c` files are also copied in.
  - `python`: tries `compile()` on each attached file and uses the first that
    parses cleanly, renamed `program.py`.
  - `all_files`: skips main-file detection entirely and dumps every attached
    file flat into `code/{test_id}/{group_id}/{sub_id}/` (no `src/` subfolder).

## 4. novatest.py — orchestrator

```
python novatest.py {test_id} gen_ref
python novatest.py {test_id} test {group_id}
python novatest.py {test_id} test {group_id} {sub_id}
```

- On startup, always rebuilds the `novatest` Docker image from `Dockerfile` and
  removes any leftover `novatest_instance` container.
- `gen_ref` runs the full test config against `code/{test_id}/reference/reference/`
  (group_id and sub_id both hardcoded to `"reference"`). Note:
  `generate_reference_output()` (which would copy runner output back into
  `tests/{test_id}/*.output` as fixtures) exists but is **dead code — not called**
  by the `gen_ref` command path. Reference output must currently be copied by hand.
- `test {group_id}` runs every submission under `code/{test_id}/{group_id}/`,
  writes `test_{test_id}_{group_id}.csv`.
- `test {group_id} {sub_id}` runs one submission, writes
  `test_{test_id}_{group_id}_{sub_id}.csv`.
- Per submission, a fresh container is run with:
  - submission `src/` → `/source` (rw)
  - `tests/{test_id}/` → `/test_config` (ro)
  - submission `output/` → `/test_output` (rw)
  - a generated `job_config.json` → `/job_config.json` (ro)
  - `network_mode="none"` — **no network access inside the container** (sandboxing).
- `program_filename` in `test_config.json` is either a literal filename stem, or
  the sentinel `"_java"`, which tells novatest to auto-detect the `.java` file
  already extracted into the submission and use its basename.

## 5. test_config.json schema

Required top-level keys (accessed unconditionally — omitting them raises `KeyError`):

| Key | Type | Notes |
|---|---|---|
| `global_env` | object | base template variables, merged under job-level `global_env` (job wins on conflicts) |
| `program_filename` | string | literal filename stem, or `"_java"` for auto-detect |

Optional top-level keys:

| Key | Type | Notes |
|---|---|---|
| `test_cases` | **array of test case objects** (§7) — *not* a round object, see the warning in §6 | the un-numbered "default" round, run before `test_rounds` |
| `test_rounds` | array of round objects (§6) | run in order, each gets a numeric `round_id` |
| `init_cmds` | array of command strings | run once per container, before any round |
| `importer_tags` | object | merged into every submission's `tags.json` on import |

## 6. Round object (`test_rounds` entries only)

**Important, confirmed by running it:** this round-object shape (`round_name`,
`pass_previous`, `repeat_count`, `repeat_random`, `mean_values`,
`prerun_commands` wrapping a nested `test_cases` array) only applies to entries
of `test_rounds`. The top-level `test_cases` key is **not** a round object —
it must be the bare array of test case objects (§7) directly. This is because
`runner.py`'s un-numbered-round path does `selected_round = test_config` and
then reads `selected_round['test_cases']` straight as the list to iterate;
wrapping it in `{round_name: ..., test_cases: [...]}` makes runner.py iterate
over the dict's *keys* (`"round_name"`, `"test_cases"`, as strings) instead of
test case objects, crashing with `TypeError: 'str' object does not support
item assignment` at `runner.py:190`. Concretely: the top-level `test_cases`
round has no `round_name`, no round-level `pass_previous`/`repeat_count`/
`repeat_random`/`mean_values`/`prerun_commands` — those features are exclusive
to `test_rounds`.

| Key | Type | Default | Notes |
|---|---|---|---|
| `enabled` | bool | `true` | if `false`, the entire round is skipped |
| `test_cases` | array of test case objects | — | the actual tests to run this round (required to do anything) |
| `round_name` | string | — | printed as progress (`running {round_name} on {sub_id}`) |
| `repeat_count` | int | `1` | re-runs the whole round N times; result columns get `_0`, `_1`, … suffixes |
| `repeat_random` | bool | `false` | shuffle submission order each repeat (order only, not content) |
| `pass_previous` | bool | `false` | skip a submission in this round if it failed a *previous round* |
| `mean_values` | array of string prefixes | — | for each prefix, averages numeric `{prefix}_0.._N` columns into `{prefix}_mean` (used with `repeat_count`) |
| `prerun_commands` | array of command strings | — | run inside the container before this round's test cases, every submission |

## 7. Test case object (inside a round's `test_cases` array)

| Key | Type | Default | Notes |
|---|---|---|---|
| `test_id` | string | — | keys the result dict; also selects `tests/{test_id}/{test_id}.input`/`.output` fixture files |
| `test_name` | string | — | display only |
| `command` | string | — | template-injected (§8), then **naively split on spaces** — no quoting/escaping, so paths/args must not contain spaces |
| `mode` | `"general"` \| `"drag_race"` \| `"passout"` | `"general"` | see below |
| `success_value` / `fail_value` | any | `"SUCCESS"` / `"FAIL"` | general mode only |
| `pass_previous` | bool | `false` | skip *this test* if an earlier general-mode test in the **same round** already failed |
| `repeat_amount` | int | — | drag_race only: how many times to feed the input to stdin |
| `timeout` | number (seconds) | — | drag_race only: max time to wait for output to finish |
| `replace` | object | **required** for any test case inside a `test_rounds` entry, see §6.1 below | remaps a raw result value to something else, on the novatest.py (host) side, after the container returns |

### 7.1 `replace` — result value remapping (host-side, `novatest.py:170-174`)

Previously-undocumented, and buggy. After a round's container run returns,
`run_tests` in `novatest.py` walks `current_test['test_cases']` (only reachable
when `current_test` is a round object, i.e. **only for `test_rounds` entries**
— never for the top-level `test_cases` list, since a bare list makes
`'test_cases' in current_test` false) and, for every test case whose
`test_id` appears in that round's results, does an **unconditional**
`test_case['replace']` lookup — no `.get('replace', {})`, no `if 'replace' in
test_case` guard. If a test case doesn't define `replace`, this raises
`KeyError: 'replace'` and crashes the whole run, the moment that round's
result actually loads successfully for some submission.

In practice this means: **every test case inside every entry of `test_rounds`
must define `"replace": {}` (or a real mapping) or the run crashes** — except
round 0, which is currently shielded from ever reaching this code by bug #1
below (its `results['test_results']` is always the *previous* round's stale
data, whose keys never match round 0's own test_ids, so the lookup is never
reached). Rounds 1+ have no such shield and hit it immediately. Confirmed by
running this repo's own example (`docs/EXAMPLE.md`): the Performance round
(`test_rounds[1]`) crashed with this exact `KeyError` until `"replace": {}`
was added to its test case.

When populated, `replace` is a `{raw_value: new_value}` map: if the test's raw
result equals one of the keys, it gets swapped for the corresponding value
before being written into the results DataFrame — e.g. remapping a numeric
`drag_race` time to a coarser bucket, or a custom `fail_value` to a friendlier
label, without changing what actually got graded.

### Modes

- **`general`** — runs `command` with the fixture `.input` piped to stdin (stdout+stderr
  merged), writes it to `{test_id}.output` in the container's `/test_output`, then
  compares (`.strip()`-trimmed) against the fixture `.output`. Result is
  `success_value` or `fail_value`. A failing general test flips `passed_previous`
  for the rest of the round (gates subsequent `pass_previous: true` tests, and the
  overall submission's `passed_all`).
- **`drag_race`** — a throughput benchmark: feeds the `.input` fixture to the
  process's stdin `repeat_amount` times back-to-back on one thread while another
  thread drains stdout, and times the whole exchange. Result is elapsed seconds,
  or the string `"INVALID TEST"` if the total bytes read back don't equal
  `len(expected_output) * repeat_amount` (i.e. the program didn't echo back the
  expected volume of output). Never affects `passed_previous`.
- **`passout`** — just runs `command` with the `.input` fixture and records the
  raw (newline-stripped) stdout as the result value; no pass/fail comparison.
  Never affects `passed_previous`.

## 8. Template variable injection (`{...}` substitution)

`inject_env` repeatedly applies `str.format(**global_env)` to a command string
until no `{` remains, so nested references work
(e.g. `{workdir}/{filename}` where `filename` is itself templated). Applied to
every `command`, `init_cmds` entry, and `prerun_commands` entry.

Built-in `global_env` keys supplied by novatest.py's job config (always present,
job-level, override anything of the same name in `test_config.json`'s
`global_env`):

- `sourcedir` → `/source`
- `workdir` → `/work`
- `filename` → the detected/configured program filename stem

Note: nothing creates `/work` — a command that needs it must `mkdir` it itself
(e.g. via `init_cmds`), unless the tool being invoked creates its own output dir
(`javac -d` does).

## 9. runner.py result files

Written into `/test_output` (bind-mounted to the submission's `output/` folder):

- `{test_id}.output` — raw stdout capture for every general/passout test
- `result.json` — for the un-numbered `test_cases` round: `{"test_results": {...}, "passed_all": bool}`
- `result{round_id}.json` — same shape, once per entry in `test_rounds`

## 10. template.py — grade report generation

```
python template.py {csv_path} {template_name}      # template_name has no extension
```

- Reads the CSV produced by `novatest.py test`, and for every row renders
  `templates/{template_name}.docx` via `docxtpl`, using the row's non-NaN columns
  as template variables, plus `sum` and `avg` (`statistics.mean`) as callables.
- Requires a `student_name` column (comes from the importer's `student name` tag,
  space-stripped to `student_name` by `fetch_additional_tags`).
- Output: `generated_templates/{test_id}/{group_id}/{sub_id} ({student_name}).docx`.

## 11. Dockerfile / runtime environment

`debian:bullseye-slim` + `default-jdk`, `python3`/`pip`, `gcc`/`build-essential` —
so `command` strings can invoke `javac`/`java`, `python3`, or `gcc`/a compiled
binary out of the box. No network at test-run time (`network_mode="none"`).

## 12. Known bugs / quirks (relevant to building a demo)

1. **Round 0 result file mismatch — confirmed by running it** (`novatest.py:214-217`)
   — for round `round_id=0` (the *first* entry of `test_rounds`), `run_test` uses
   `if round_id:` to decide the result filename, and `0` is falsy in Python.
   Runner correctly writes `result0.json`, but novatest looks for `result.json`
   instead. In `docs/EXAMPLE.md`'s `sumlines` config, the top-level `test_cases`
   round runs first and writes a real `result.json`; when `test_rounds[0]`
   ("Correctness") then runs, its container correctly writes `result0.json` with
   the real per-test results (verified on disk, e.g. for `alice`:
   `{"basic": "SUCCESS", "negative": "SUCCESS", "whitespace": "SUCCESS",
   "empty_line": "SUCCESS"}`) — but `novatest.py` re-reads the *stale*
   `result.json` from the earlier smoke round instead. The result: the final
   CSV from `python novatest.py sumlines test class_a` has no `basic`/
   `negative`/`whitespace`/`empty_line` columns at all — instead it has
   `smoke_x`/`smoke_y` (pandas' outer-merge collision suffixes, from the same
   `{"smoke": ...}` dict getting merged in twice). The real Correctness-round
   data sits correctly on disk in `result0.json` for every submission but never
   reaches the CSV or the generated `.docx` reports. **This is not
   theoretical** — every use of `test_rounds` hits it on its first entry,
   silently, with no error and no warning. `docs/EXAMPLE.md` documents it as a
   live example rather than fixing it, per the repo owner's request to leave
   `novatest.py` untouched for now.
2. **`importer_tags` is dead** (`importer.py:172`) — the config-existence check is
   `os.path.exists("tests/{test_id}/test_config.json")`, a literal string missing
   the `f` prefix, so it never matches a real path and `test_config` is always
   `{}` during import. `importer_tags` currently has no effect.
3. **Python extract mode only ever pulls the single detected file**
   (`importer.py:154`) — `extract_program_files` is called with extension
   `.python` (i.e. `'.' + extract_mode`) instead of `.py`, so companion Python
   files beyond the auto-detected entrypoint are never extracted.
4. **Misleading error message** (`novatest.py:224`) — `print(f"failed to find
   java filename on {test_id}")` references the module-level CLI `test_id`
   global (not the submission actually being processed), since `run_test`'s own
   parameters don't include `test_id`. It won't crash (Python resolves it from
   module scope) but the message doesn't identify which submission failed.
5. **No quoting/escaping in `command`** — commands are split with
   `str.split(" ")`, so any path or argument containing a space breaks. Keep the
   demo project's paths space-free.
6. ~~No root `requirements.txt`~~ — **fixed**: a root `requirements.txt`
   (`docker`, `pandas`, `tqdm`, `docxtpl`, `numpy`) now exists.
7. **`replace` is a required field with no default, but only inside
   `test_rounds` — confirmed by running it** (`novatest.py:170-174`) — see §7.1.
   Every test case in every `test_rounds` entry must define `"replace": {}` (or
   a real mapping) or the run crashes with `KeyError: 'replace'` the moment
   that round's result loads successfully — which, ironically, bug #1 above
   currently prevents round 0 from ever doing, so round 0 is accidentally
   shielded from this one while every later round is not.
