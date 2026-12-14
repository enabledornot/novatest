# novatest — Complete Reference

Everything novatest can do, and every setting `test_config.json` accepts.
Reverse-engineered from source and verified by actually running the
`sumlines` example (`docs/EXAMPLE.md`) end-to-end — this describes behavior
*as implemented and observed*, not just as read. Where behavior was buggy,
that's called out inline rather than assumed away.

Two distinct things share the name "test_id" in this tool — worth naming up
front to avoid confusion throughout this doc:
- the **assignment id** — the first CLI argument (`sumlines` in the example),
  keys the `tests/{assignment_id}/` and `code/{assignment_id}/` directories.
- a **test case id** — the `test_id` field inside a test case object (`basic`,
  `negative`, ...), keys one `.input`/`.output` fixture pair and one entry in
  the results dict.

## 1. Pipeline

```
import/*.zip  --[importer.py]-->  code/{assignment_id}/{group_id}/{sub_id}/src/*
                                          |
tests/{assignment_id}/test_config.json --[novatest.py]--> one Docker container
tests/{assignment_id}/*.input, *.output   |                per (submission, round)
                                          v
                        code/{assignment_id}/{group_id}/{sub_id}/output/
                              result.json / result{round_id}.json / *.output
                                          |
                                  [novatest.py CLI]
                                          v
                        test_{assignment_id}_{group_id}.csv
                                          |
                                    [template.py]
                                          v
              generated_templates/{assignment_id}/{group_id}/{sub_id}.docx
```

Each **round** of testing runs as its own, fresh Docker container per
submission — `network_mode="none"` (no network access), submission `src/`
mounted read-write, `tests/{assignment_id}/` mounted read-only. Nothing
persists between container runs (including `/work` — see §6).

## 2. Setup

```
pip install -r requirements.txt   # docker, pandas, tqdm, docxtpl, numpy
```
Docker must be running. novatest rebuilds the `novatest` image from the
repo's `Dockerfile` on every invocation (Ubuntu noble with Temurin JDK 21,
`python3` in a venv, `gcc`/build-essential, valgrind, and a pinned Rust
toolchain — so `command` strings can invoke `javac`/`java`, `python3`,
`gcc`/a compiled binary, or `rustc`/`cargo`), and stops/removes any
leftover `novatest_instance` container from a previous run before starting.

## 3. CLI reference

### `novatest.py` — run tests

```
python novatest.py {assignment_id} gen_ref
python novatest.py {assignment_id} test {group_id}
python novatest.py {assignment_id} test {group_id} {sub_id}
```

- `gen_ref` runs the full test config against a fixed location,
  `code/{assignment_id}/reference/reference/` (`group_id` and `sub_id` are
  both hardcoded to `"reference"`) — i.e. keep your answer key there. Doesn't
  print or save a CSV; use it to sanity-check the test suite itself. (Note:
  the `generate_reference_output()` function, which would copy the reference
  run's output back into `tests/{assignment_id}/*.output` as fixtures, exists
  in the source but is dead code — not called by this command. Fixtures must
  be authored/copied by hand.)
- `test {group_id}` grades every submission under
  `code/{assignment_id}/{group_id}/`, writes
  `test_{assignment_id}_{group_id}.csv`.
- `test {group_id} {sub_id}` grades one submission, writes
  `test_{assignment_id}_{group_id}_{sub_id}.csv`. **Inconsistency:** this CSV
  is written without `index=False` (unlike the `test {group_id}` case above),
  so it has a stray, unnamed pandas row-index column that the multi-submission
  CSV doesn't.
- If a submission's `program_filename` can't be resolved at all (only
  possible with the `"_java"` sentinel, when no `.java` file exists in that
  submission's `src/`), the run doesn't just print a warning and move on —
  it prints `failed to find java filename on {assignment_id}` and then
  **crashes the entire process** a moment later
  (`TypeError: 'NoneType' object is not subscriptable`, in `run_tests`),
  losing every remaining submission and round in that invocation, not just
  the one submission with the missing file. Confirmed by running it against a
  submission with no `.java` file present.

### `importer.py` — bulk-unzip a Blackboard submission export

```
python importer.py import {assignment_id} {zip_path} {java|c|python|rust|all_files}
```

(the literal `import` argument is read but never checked — anything works there.)

**This parser is written specifically for Blackboard Learn's "Assignment File
Download" bulk-export zip format** — the per-student `.txt` receipt layout
(`Name:`/`Date Submitted:`/`Files:` fields), the
`Keyword Submission<username>_attempt_<timestamp>.txt` filename pattern, and
the `group_id`-from-zip-filename convention below are all Blackboard-specific
conventions, not a generic LMS format. Pointing it at an export from Canvas,
Moodle, Gradescope, etc. will not work without rewriting `regex_parse_title`/
`parse_submission_contents` in `importer.py` for that platform's export
layout.

- Expects a zip containing one `.txt` "receipt" per student, named like
  `Keyword Submission<username>_attempt_<YYYY-MM-DD-HH-MM-SS>.txt`, whose body
  has `Name:`, `Date Submitted:`, and a `Files:` section pairing original
  filenames to their in-zip paths — this is Blackboard's own receipt format,
  generated automatically inside its bulk-download zip.
- `group_id` is derived from the zip's own filename (Blackboard names bulk
  downloads like `gradebook_CourseID_AssignmentName_timestamp.zip`):
  `"_".join(zip_filename.split("_")[2:5])`, where `zip_filename` is the
  **basename only** — the code strips a leading path with
  `zip_path.split("/")[-1]` first. **This only recognizes `/` as a path
  separator, never `\`.** On Windows, passing anything other than a bare
  filename with no directory component — a relative path with backslashes,
  or an absolute `C:\...` path — skips that stripping step, so the *whole
  path* gets fed into the `_`-split instead of just the filename. If any
  directory in that path happens to contain an underscore, this silently
  computes the wrong `group_id` (verified: `C:\Users\instructor\My_Downloads\gb_download_CS101_HW3_....zip`
  derives `"download_CS101_HW3"` instead of the intended group name) — no
  error, submissions just land in an unexpected group folder. Safest usage:
  `cd` into the directory holding the zip (or the `import/` folder) and pass
  just the filename.
- On re-import (running `importer.py` again over an updated export of the
  same assignment), any `tags.json` that already exists for a submission
  keeps its existing values over freshly re-parsed ones on a per-key basis
  (`extra_tags | existing_tags` — the right-hand dict wins in a Python `|`
  merge) — so hand-edited tags survive a re-import, but so does any
  previously-parsed data that's since gone stale (e.g. an updated submission
  timestamp won't overwrite an already-recorded one).
- The `student name` tag is extracted by taking everything after `Name: ` on
  that line and dropping the **last** space-separated token
  (`" ".join(line[6:].split(' ')[:-1])`) — this assumes Blackboard's line
  always ends with a trailing `(username)`-style token to discard. If a given
  export's `Name:` line doesn't have one, this silently drops the real last
  name instead.
- Writes each submission to `code/{assignment_id}/{group_id}/{sub_id}/`, plus
  a `tags.json` with `student name`/`submission date` (and anything from
  `importer_tags`, see §5.1 — currently non-functional, see KNOWN_DEFECTS.md D5).
- `extract_mode`:
  - `java` — finds the first attached file containing a `class` declaration
    followed by `public static void main`, renames it `{ClassName}.java`,
    copies in all other `.java` files too.
  - `c` — finds the first attached file with a line starting `int main(`,
    renames it `program.c`, copies in all other `.c` files too.
  - `python` — finds the first attached file that `compile()`s cleanly,
    renames it `program.py`, copies in all other `.py` files too.
  - `rust` — finds the first attached file with a line starting `fn main(`
    or `pub fn main(`, renames it `program.rs`, copies in all other `.rs`
    files too (so `mod foo;` resolves to a sibling `foo.rs`). Compile with
    e.g. `rustc /source/program.rs -o program`. The grading container has no
    network, so crates.io dependencies aren't available.
  - Brightspace only (`java`/`c`/`rust`, not `python`): an attempt with no
    source file still counts as a code attempt if it has a `.txt` file with a
    detectable main (code pasted into a text file). That file becomes the
    main program, and a `NOTE` line is printed. The log lists the file names
    in every attempt it skips, so you can confirm they're reports.
  - `all_files` — skips entry-point detection, dumps everything flat into
    `code/{assignment_id}/{group_id}/{sub_id}/` (no `src/` subfolder — though
    an empty, unused `src/` still gets created alongside it as a harmless
    side effect of shared setup code).

### `template.py` — render per-student grade reports

```
python template.py {csv_path} {template_name}    # template_name has no extension
```

Reads a CSV produced by `novatest.py test`, and for every row renders
`templates/{template_name}.docx` (a Jinja-templated Word doc, via `docxtpl`)
using the row's non-empty columns as template variables, plus `sum` and `avg`
(`statistics.mean`) available as callables inside the template. Requires a
`student_name` column. Output:
`generated_templates/{assignment_id}/{group_id}/{sub_id} ({student_name}).docx`.

## 4. Directory conventions

| Path | Purpose |
|---|---|
| `tests/{assignment_id}/test_config.json` | the test definition (§5) |
| `tests/{assignment_id}/{test_case_id}.input` | stdin fixture for one test case |
| `tests/{assignment_id}/{test_case_id}.output` | expected stdout fixture for one test case (not used by `passout` mode) |
| `code/{assignment_id}/{group_id}/{sub_id}/src/` | a submission's source files |
| `code/{assignment_id}/{group_id}/{sub_id}/tags.json` | optional per-submission metadata, merged into results (§5.6) |
| `code/{assignment_id}/{group_id}/{sub_id}/job_config.json` | generated fresh by `novatest.py` before every round; mounted read-only into the container as `/job_config.json` |
| `code/{assignment_id}/{group_id}/{sub_id}/output/` | where a run's `result*.json` and raw `*.output` files land |
| `templates/{name}.docx` | a docxtpl template for `template.py` |
| `generated_templates/{assignment_id}/{group_id}/{sub_id} ({student_name}).docx` | a rendered report |

`code/`, `tests/`, `import/`, `templates/`, `generated_templates/`, `*.csv`
are gitignored by default (real student data shouldn't be committed); see
`.gitignore` for the narrow exceptions carved out for the `sumlines` example.

## 5. `test_config.json` reference

### 5.1 Top-level keys

| Key | Type | Required | Notes |
|---|---|---|---|
| `global_env` | object | **yes** | base template variables (§6); merged *under* job-level env, so `sourcedir`/`workdir`/`filename` here get overridden |
| `program_filename` | string | **yes** | a literal filename stem, or the sentinel `"_java"` to auto-detect the `.java` file present in a submission's `src/` regardless of its name |
| `test_cases` | array of test case objects (§5.4) | no | the un-numbered "default" round, run first, before `test_rounds` — see the warning in §5.2, **this must be a bare array**, not a round object |
| `test_rounds` | array of round objects (§5.3) | no | run in order after `test_cases`; each entry gets a numeric `round_id` starting at 0 |
| `init_cmds` | array of command strings | no | run once, unconditionally, at the start of **every** container (i.e. every round, every submission) — see §6 |
| `importer_tags` | object | no | intended to merge into every submission's `tags.json` on import — currently has no effect, see KNOWN_DEFECTS.md D5 |

### 5.2 ⚠ `test_cases` vs `test_rounds` — different shapes

This is the single most important, easy-to-get-wrong distinction in the whole
schema, and getting it wrong crashes the run:

- The **top-level `test_cases`** key must be a **flat array of test case
  objects** (§5.4) directly — nothing else. `runner.py`'s un-numbered-round
  path does `selected_round = test_config` and then reads
  `selected_round['test_cases']` straight as the list to iterate. Wrapping it
  in a round object (`{"round_name": ..., "test_cases": [...]}`, matching how
  `test_rounds` entries look) makes `runner.py` iterate over that dict's
  *keys* instead of test case objects, crashing with `TypeError: 'str'
  object does not support item assignment`.
- **Every entry of `test_rounds`**, by contrast, **is** a round object
  (§5.3) — `{"test_cases": [...], ...other round-level keys}`.

Consequence: round-level features (`round_name`, `pass_previous`,
`repeat_count`, `repeat_random`, `mean_values`, `prerun_commands`, `enabled`)
are **only available inside `test_rounds` entries**. The top-level
`test_cases` round always runs once, always attempts every submission, has no
name, and can't be gated on anything.

### 5.3 Round object (`test_rounds` entries only)

| Key | Type | Default | Notes |
|---|---|---|---|
| `test_cases` | array of test case objects (§5.4) | — | required to do anything |
| `round_name` | string | — | printed as progress: `running {round_name} on {sub_id}` |
| `enabled` | bool | `true` | if `false`, the entire round is skipped |
| `pass_previous` | bool | `false` | skip a submission in **this round** if it failed any **earlier round** (tracked across the whole run via a `failed_previous` set) |
| `repeat_count` | int | `1` | re-runs the whole round N times; result columns get `_0`, `_1`, … suffixes |
| `repeat_random` | bool | `false` | shuffle the order submissions are graded in, once per repeat (order only — doesn't change what's tested) |
| `mean_values` | array of string prefixes | — | for each prefix, averages the numeric `{prefix}_0.._N` columns (from `repeat_count`) into a new `{prefix}_mean` column. **Needs `repeat_count` set to do anything** — without the `_0`/`_1`/… suffixes, the regex that finds columns to average matches nothing, so the `_mean` column is silently all-`NaN` rather than an error |
| `prerun_commands` | array of command strings | — | run inside the container, once per submission, before this round's test cases (after `init_cmds`) |

### 5.4 Test case object

| Key | Type | Default | Notes |
|---|---|---|---|
| `test_id` | string | — | **required.** Keys the results dict, and selects `tests/{assignment_id}/{test_id}.input`/`.output` |
| `test_name` | string | — | display only |
| `command` | string | — | **required.** Template-injected (§6), then **split naively on spaces** — no quoting/escaping, so paths/args must not contain spaces |
| `mode` | `"general"` \| `"drag_race"` \| `"passout"` | `"general"` | see §6 |
| `success_value` / `fail_value` | any (JSON value) | `"SUCCESS"` / `"FAIL"` | general mode only |
| `pass_previous` | bool | `false` | skip **this test** if an earlier general-mode test *in the same round* already failed (independent of the round-level `pass_previous` in §5.3) |
| `repeat_amount` | int | — | `drag_race` only: how many times to feed the fixture input to stdin |
| `timeout` | number (seconds) | — | `drag_race` only: max time to wait for the process to finish echoing output |
| `replace` | object | **required inside `test_rounds`**, see §5.5 | a `{raw_value: new_value}` remap applied after the result comes back |

### 5.5 `replace` — result value remapping

A post-processing step, on the `novatest.py` (host) side, that runs *after* a
round's container returns: for every test case in that round whose
`test_id` appears in the results, if the raw result value is a key in
`replace`, it gets swapped for the corresponding value before being written
into the DataFrame/CSV. Useful for e.g. bucketing a numeric `drag_race` time,
or relabeling a custom `fail_value`, without touching what was actually
graded. Pass `{}` for a no-op.

**This field is currently required, with no default, for every test case
inside every `test_rounds` entry** — omitting it crashes the whole run with
`KeyError: 'replace'` the moment that round's results load successfully (see
KNOWN_DEFECTS.md D4). It's *not* needed on the top-level `test_cases` list, since that
code path is never reached there (§5.2 means `'test_cases' in current_test`
is false for a bare array).

### 5.6 `tags.json` — per-submission metadata

Optional file at `code/{assignment_id}/{group_id}/{sub_id}/tags.json`, e.g.:

```json
{ "student name": "Alice Nguyen", "submission date": "2026-08-27 09:14:02" }
```

Every key present gets space-stripped (`"student name"` → `student_name`)
and merged as an extra column into that submission's row of the results CSV
— independent of `importer.py` (`importer_tags`), you can author these by
hand for any submission. `template.py` requires a `student_name` column to
be present.

## 6. Template variable injection (`{...}` substitution)

Every `command`, `init_cmds` entry, and `prerun_commands` entry gets run
through `str.format(**global_env)` repeatedly until no `{` remains — so
nested references work (e.g. `{workdir}/{filename}` where `filename` is
itself a template variable).

Built-in `global_env` keys, always present, always override same-named keys
in `test_config.json`'s own `global_env`:

| Key | Value |
|---|---|
| `sourcedir` | `/source` (the submission's `src/`, read-write) |
| `workdir` | `/work` (empty — **nothing creates this directory**; a command that needs it must `mkdir` it itself via `init_cmds`, unless the tool creates its own output dir, as `javac -d` does) |
| `filename` | the resolved `program_filename` (literal, or the `_java`-detected class name) |

## 7. Test modes

- **`general`** — runs `command` with the fixture `.input` on stdin (stdout +
  stderr merged), saves it to `{test_id}.output`, and compares it
  (`.strip()`-trimmed as one whole blob, not line-by-line) against the
  fixture `.output`. Result is `success_value` or `fail_value`. A failing
  general test flips a per-round `passed_previous` flag for the rest of that
  round (gates later `pass_previous: true` test cases) and marks the whole
  submission's `passed_all` false for that round.
- **`drag_race`** — a throughput benchmark. Feeds the `.input` fixture to the
  process's stdin `repeat_amount` times back-to-back, on one continuous
  stream to a single process invocation, timing the whole exchange. Result is
  elapsed seconds, or the string `"INVALID TEST"` if the total bytes read
  back don't equal `len(expected .output) * repeat_amount` — i.e. the program
  didn't echo back the expected volume of output for every repeat. This
  requires the program to process the stream as independent, stateless
  per-record chunks; any student bug that leaks state between records (e.g.
  forgetting to reset a running total) tends to also fail this check, since
  output length drifts. Never affects `passed_previous`.
- **`passout`** — runs `command` with the `.input` fixture and records stdout
  as the result value, with **every newline character removed** (not just
  leading/trailing whitespace trimmed — `.replace("\n", "")`), so multi-line
  output gets silently concatenated into one line with nothing between the
  joined lines. No comparison at all — useful for capturing free-form output
  for manual review. Never affects `passed_previous`.

## 8. Known issues

Full defect log, with reproduction evidence for each: **[KNOWN_DEFECTS.md](KNOWN_DEFECTS.md)**.
Quick index (`D#` refers to that file):

| D# | Status | Summary |
|---|---|---|
| D1 | **Fixed** | Round 0 of `test_rounds` used to read the wrong result file, silently substituting stale data from whatever ran before it. |
| D2 | Open | `program_filename: "_java"` finding no `.java` file crashes the entire run, not just that submission — and the crash's own diagnostic names the wrong assignment id. |
| D3 | Open | `importer.py`'s `group_id` derivation breaks on Windows-style paths (only `/` is treated as a separator). |
| D4 | Open | `replace` (§5.5) is required with no default for any test case inside `test_rounds` — omitting it crashes with `KeyError: 'replace'`. |
| D5 | Open | `importer_tags` has no effect (a missing `f` prefix breaks the config-existence check in `importer.py`). |
| D6 | **Fixed** | Python `extract_mode` in `importer.py` used to extract only the single auto-detected entrypoint file, never companion `.py` files. |
| D7 | Open, minor | The single-submission CSV (`test {group_id} {sub_id}`) is missing `index=False`, unlike the multi-submission CSV. |
| D8 | Open, minor | `mean_values` without `repeat_count` silently produces an all-`NaN` column instead of erroring. |
| D9 | **Fixed** | `importer.py brightspace` could grade an outdated attempt: attempts were never actually sorted by date, a newer attempt with no detectable main fell back to an older one, and leftover folders from earlier imports were graded silently. Now imports the newest attempt containing code (report-only attempts are skipped). |
| D10 | **Fixed** | `importer.py brightspace` misread submission times from 1:00–1:29 (e.g. `105 PM` as 10:05 PM), corrupting attempt ordering. |

Plus a few things that are working as coded rather than defects (no command
quoting, `passout`'s newline-joining, the Blackboard name-parsing assumption)
— see the bottom of `KNOWN_DEFECTS.md`.
