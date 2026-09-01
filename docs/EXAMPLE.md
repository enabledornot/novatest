# Example: "Sum of Lines" (`sumlines`)

A worked example assignment used to exercise novatest's features end-to-end.
Read [FEATURES.md](FEATURES.md) first for what each config key means — this
doc just walks through one concrete, runnable instance of it, and has actually
been run end-to-end (see "What we learned by running it" below).

## The assignment

Read lines from stdin, each containing zero or more space-separated integers,
until EOF. For each line, print the sum of that line's integers (a blank line
prints `0`).

## Layout

```
tests/sumlines/test_config.json         # the full test config (see below)
tests/sumlines/*.input, *.output        # fixtures, one pair per test_id

code/sumlines/reference/reference/src/LineSum.java   # answer key, used by gen_ref
code/sumlines/class_a/alice/src/Solution.java        # 5 synthetic submissions,
code/sumlines/class_a/bob/src/Broken.java            # each deliberately exercising
code/sumlines/class_a/carol/src/CarolSum.java        # a different part of the
code/sumlines/class_a/dave/src/SlowSum.java          # feature surface (see table)
code/sumlines/class_a/erin/src/Accumulator.java
code/sumlines/class_a/*/tags.json       # per-submission metadata merged into results

templates/grade_report.docx             # docxtpl template for template.py
templates/build_grade_report_template.py  # regenerates the .docx above (needs python-docx)
```

Each submission uses a differently-named class on purpose: `program_filename`
is set to the `"_java"` sentinel in `test_config.json`, which tells novatest to
auto-detect whichever `.java` file is present in a submission's `src/`,
regardless of naming convention — the way a real batch of student code would
look after `importer.py` extracted it.

## What the config exercises

`tests/sumlines/test_config.json` is one config that touches nearly every knob
documented in FEATURES.md: `global_env`, the `"_java"` auto-detect sentinel,
`init_cmds` (compiles once per container run via `javac -d {workdir}
{sourcedir}/{filename}.java`), the un-numbered `test_cases` round used as a
compile/smoke check with custom `success_value`/`fail_value`
(`COMPILES_OK`/`NO_COMPILE`), three `test_rounds` (Correctness, Performance,
Edge Case Review), round-level `pass_previous` (Correctness is skipped
entirely for a submission that failed the smoke round), test-level
`pass_previous` (the `whitespace` test is skipped if `basic` already failed,
independently of the round-level gate), all three test `mode`s
(`general`/`drag_race`/`passout`), and `repeat_count` + `repeat_random` +
`mean_values` together in the Performance round. Every test case inside
`test_rounds` also carries `"replace": {}` — a currently-required no-op field;
see FEATURES.md §7.1.

## What each submission demonstrates

| sub_id | behavior | demonstrates |
|---|---|---|
| `alice` | fully correct | baseline: everything passes |
| `bob` | syntax error, won't compile | `NO_COMPILE`; round-level `pass_previous` blanks the Correctness round; Performance still attempts to run against a non-compiling program and comes back `INVALID TEST` rather than crashing |
| `carol` | skips printing on blank lines instead of printing `0` | fails only `empty_line` — independent per-test grading, no cascade |
| `dave` | correct logic, `Thread.sleep(2)` per line | passes every correctness test like alice, but visibly slower `perf_0/1/2` (~4.9s vs ~0.1s) |
| `erin` | never resets her running total between lines (classic "forgot to reset the accumulator" bug) | passes `smoke` (single line, so the bug never shows) and `negative` (coincidence — see below), but fails `basic` and `empty_line`; `whitespace` (test-level `pass_previous`) is skipped entirely as a direct result — the submission that shows test-level gating actually firing. Bonus: her `perf` also comes back `INVALID TEST`, because the running total grows across the 2000 repeated lines instead of staying constant-length — `drag_race`'s byte-count check catches the state leak too. |

## Running it

```
pip install -r requirements.txt        # docker, pandas, tqdm, docxtpl, numpy
# Docker Desktop must be running

# 1. Sanity-check the test suite itself against the reference solution
python novatest.py sumlines gen_ref

# 2. Grade every submission in class_a
python novatest.py sumlines test class_a
# -> test_sumlines_class_a.csv

# 3. Grade a single submission
python novatest.py sumlines test class_a alice

# 4. Render a .docx grade report per student from the CSV
python template.py test_sumlines_class_a.csv grade_report
# -> generated_templates/sumlines/class_a/<sub_id> (<student name>).docx
```

## What we learned by running it

This example has actually been run end-to-end, and it surfaced two real bugs
in novatest.py — both documented in detail in FEATURES.md, neither fixed here
(novatest.py/importer.py/runner.py were deliberately left untouched):

- **The top-level `test_cases` key is a bare array, not a round object**
  (FEATURES.md §6). Wrapping it in `{round_name, test_cases: [...]}` — the
  natural-looking thing to try, matching a `test_rounds` entry's shape —
  crashes `runner.py` with `TypeError: 'str' object does not support item
  assignment`. This example's config uses the correct (flat-array) form.
- **`novatest.py:214`'s round-0 bug is real, not just a code-reading
  concern** (FEATURES.md bug #1). Run `python novatest.py sumlines test
  class_a` yourself and open `test_sumlines_class_a.csv`: there is no
  `basic`/`negative`/`whitespace`/`empty_line` column. Instead there's
  `smoke_x`/`smoke_y` — pandas' collision-suffixing from the *same* stale
  smoke-round data getting merged in twice, once under its own name and once
  under what should have been the Correctness round. The real Correctness
  data is sitting correctly on disk in every submission's
  `code/sumlines/class_a/{sub_id}/output/result0.json` — it just never makes
  it into the CSV or the generated `.docx` reports. Compare that file's
  content against the table above to see the tests actually did run
  correctly; only the aggregation step loses them.

Cross-check the rest of the CSV against the table above — that's the point of
hand-picked, deliberately-buggy submissions: you know exactly what each row
should say before you run it.
