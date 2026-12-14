# novatest — Known Defects

A standalone defect log for `novatest.py`, `importer.py`, and `runner.py`.
Every entry here was found by reading the source and then **confirmed by
actually running it** — either via `docs/EXAMPLE.md`'s `sumlines` example or a
dedicated throwaway reproduction — not left as a static-analysis guess. See
`docs/FEATURES.md` for how the tool is supposed to behave; this file only
tracks where the real behavior diverges from that.

Status legend: 🔴 Open · 🟢 Fixed

## 🟢 D1 — Round 0 of `test_rounds` read the wrong result file

- **Where:** `novatest.py`, `run_test` (was line ~215)
- **Status:** Fixed — `if round_id:` changed to `if round_id is not None:`
- **Symptom:** `round_id` is `0` for the first entry of `test_rounds`, and `0`
  is falsy in Python, so the old check took the "no round" branch and read
  `result.json` (stale data from whatever ran just before it, e.g. the
  top-level `test_cases` round) instead of `result0.json` (the round's own
  real results, correctly written by `runner.py` regardless).
- **Impact before the fix:** every use of `test_rounds` silently lost its
  first round's data. With a top-level `test_cases` round present, the
  symptom was a duplicated `smoke_x`/`smoke_y` column pair in the output CSV
  where the real Correctness-round columns should have been, and no error at
  all. With `test_rounds` used alone (no top-level `test_cases`), there is no
  stale file to fall back to, so it instead crashed immediately with
  `FileNotFoundError` on the very first submission, every time — confirmed
  both ways with dedicated reproductions.
- **Evidence:** before the fix, `python novatest.py sumlines test class_a`
  produced a CSV with no `basic`/`negative`/`whitespace`/`empty_line`
  columns; after, the same command produces them correctly (e.g. `carol`
  comes back `SUCCESS`/`SUCCESS`/`SUCCESS`/`FAIL`, matching her
  intentionally isolated `empty_line` bug).

## 🔴 D2 — `program_filename: "_java"` crashes the whole run if no `.java` file is found

- **Where:** `novatest.py`, `run_test` / `run_tests`
- **Status:** Open
- **Symptom:** `find_program_filename` returns `None` when `program_filename`
  is `"_java"` and a submission's `src/` has no `.java` file. `run_test`
  prints `failed to find java filename on {assignment_id}` and then
  implicitly returns `None` — but the caller (`run_tests`) unconditionally
  does `results['test_results']` a few lines later with no `None` check.
- **Impact:** not a graceful per-submission skip. The printed message reads
  like a warning, but the process crashes immediately after with
  `TypeError: 'NoneType' object is not subscriptable`, losing every
  remaining submission and round in that invocation — including submissions
  that would otherwise have graded fine.
- **Secondary issue:** the printed message itself is also wrong — it uses
  the CLI-global assignment id (`test_id` at module scope), not the
  submission actually being processed, so even the crash's own diagnostic
  doesn't say which submission caused it.
- **Evidence:** reproduced with a throwaway submission containing no `.java`
  file at all:
  ```
  running tests on nofile
  failed to find java filename on sumlines
  Traceback (most recent call last):
    ...
    File "novatest.py", line 180, in run_tests
      df = pd.concat([df,pd.DataFrame([{"sub_id": sub_id, **suffix_keys(results['test_results'],repeat_sfx.format(i))}])])
  TypeError: 'NoneType' object is not subscriptable
  ```

## 🔴 D3 — `importer.py`'s `group_id` derivation breaks on Windows-style paths

- **Where:** `importer.py`, top-level script body (`group_name = "_".join(file.split("/")[-1].split("_")[2:5])`)
- **Status:** Open
- **Symptom:** the basename-extraction step only recognizes `/` as a path
  separator. Passed anything other than a bare filename — a relative path
  with backslashes, or an absolute `C:\...` path — the directory portion
  isn't stripped, and the *entire path string* gets fed into the
  underscore-split used to compute `group_id`.
- **Impact:** if any directory component in the path contains an underscore,
  the computed `group_id` is silently wrong, with no error — submissions
  land in an unexpected group folder.
- **Evidence:**
  ```python
  file = r'C:\Users\instructor\My_Downloads\gb_download_CS101_HW3_2026-01-01-00-00-00.zip'
  group_name = '_'.join(file.split('/')[-1].split('_')[2:5])
  # 'download_CS101_HW3'  <- wrong

  import os
  correct = '_'.join(os.path.basename(file).split('_')[2:5])
  # 'CS101_HW3_2026-01-01-00-00-00.zip'  <- intended
  ```
- **Workaround:** `cd` into the directory holding the zip (or `import/`) and
  pass just the filename — no path, no separators to mishandle.

## 🔴 D4 — `replace` is required with no default inside `test_rounds`

- **Where:** `novatest.py`, `run_tests` (`test_case['replace']`, no `.get()`)
- **Status:** Open
- **Symptom:** after a round's container returns, `run_tests` walks that
  round's test cases and, for every one whose `test_id` is present in the
  results, does an unconditional `test_case['replace']` lookup — no default,
  no existence check.
- **Impact:** any test case inside any `test_rounds` entry that omits
  `replace` crashes the entire run with `KeyError: 'replace'`, the moment
  that round's results actually load (which, before D1 was fixed, never
  happened for round 0 — so round 0 was accidentally shielded from this one
  while every later round was not; now that D1 is fixed, every round reaches
  this code path equally).
- **Workaround:** always set `"replace": {}` on every test case inside every
  `test_rounds` entry (a harmless no-op). Not needed on the top-level
  `test_cases` list — that code path is never reached there.

## 🔴 D5 — `importer_tags` has no effect

- **Where:** `importer.py`, top-level script body
- **Status:** Open
- **Symptom:** the config-existence check is a literal, un-interpolated
  string — `os.path.exists("tests/{test_id}/test_config.json")`, missing the
  `f` prefix — so it never matches a real path.
- **Impact:** `test_config` is always `{}` during import, so
  `importer_tags` in `test_config.json` is silently ignored; nothing from it
  ever reaches a submission's `tags.json`.

## 🟢 D6 — Python `extract_mode` dropped companion `.py` files

- **Where:** `importer.py`, `extract_zip` / `extract_zip_bs` (`extract_program_files(..., '.'+extract_mode, ...)`)
- **Status:** Fixed — the extension now comes from an explicit
  `EXTRACT_EXTENSIONS` map (`python` → `.py`, `rust` → `.rs`, …)
- **Symptom:** for `extract_mode == "python"`, the extraction extension
  passed is `'.' + extract_mode` = `.python`, not `.py`.
- **Impact:** only the single auto-detected entrypoint file (explicitly
  renamed `program.py`) gets extracted; any other `.py` files in the
  submission are silently left behind, since nothing in the submission
  actually has a literal `.python` extension to match.

## 🔴 D7 — Single-submission CSV is missing `index=False`

- **Where:** `novatest.py`, the `test {group_id} {sub_id}` CLI branch
- **Status:** Open, minor
- **Symptom:** `df.to_csv(f"test_{test_id}_{group_id}_{sub_id}.csv")` omits
  `index=False`, unlike the multi-submission branch just above it
  (`df.to_csv(f"test_{test_id}_{group_id}.csv", index=False)`).
- **Impact:** the single-submission CSV has an extra, stray, unnamed pandas
  row-index column that the multi-submission CSV doesn't — a format
  inconsistency between the two otherwise-parallel commands.

## 🔴 D8 — `mean_values` silently produces `NaN` without `repeat_count`

- **Where:** `novatest.py`, `run_tests` (`mean_values` block)
- **Status:** Open, minor
- **Symptom:** averaging is done over columns matched by the regex
  `^{prefix}_\d+$` — a name shape only produced when `repeat_count` is set
  (it's what adds the `_0`, `_1`, … suffixes). Without `repeat_count`, no
  columns match.
- **Impact:** using `mean_values` on a round that never sets `repeat_count`
  doesn't error and doesn't no-op cleanly either — it silently adds a
  `{prefix}_mean` column filled entirely with `NaN` (pandas' `.mean()` over
  zero matched columns), which can look like a real result at a glance.

## 🟢 D9 — Brightspace import could grade an outdated attempt

- **Where:** `importer.py`, `extract_zip_bs`
- **Status:** Fixed — the newest attempt *that contains source code* is
  imported, with warnings for anything that needs a human look
- **Symptom (three separate causes):**
  1. The date sort was assigned to an unused variable (`submission = dict(sorted(...))`
     instead of `submissions[name_id] = ...`), so "latest" actually meant
     "last in zip listing order". An older attempt listed last in the zip was
     graded with no warning.
  2. The rule was "latest attempt *with a detectable main*", so a newer
     attempt that failed detection (a Python syntax error, or Java written as
     `static public void main` / with tabs) silently fell back to an older one.
     If *no* attempt had a main, *every* attempt was imported and graded.
  3. Folder names include the submission date, so re-importing a newer export
     left the previous import's folder in place, and `novatest.py` grades every
     folder under the group directory.
- **Fix:** attempts are sorted by date. The attempt imported is the newest one
  containing at least one source file for the `extract_mode` (e.g. any
  `.java`). Attempts with no code at all, typically a separately uploaded
  report, are skipped, so code + report as two attempts in either order
  imports the code. A newer code attempt still beats an older one even if its
  main can't be detected; it's imported (all files) with a `WARNING` line. If
  no attempt contains code, the newest is imported with a `WARNING`. Skipped
  attempts are listed, and an existing folder for the same student from an
  earlier import triggers a `WARNING` naming it. That folder is not deleted
  automatically, since it may hold hand-written `notes.txt`.
- **Evidence:** a test zip covering code-then-report, report-then-code,
  old-working-code then newer-undetectable-code then report, and report-only
  imports, respectively: the code, the code, the newer code (with a warning),
  and the report (with a warning). An older attempt listed last in the zip is
  no longer chosen.

## 🟢 D10 — Brightspace times from 1:00–1:29 were misparsed

- **Where:** `importer.py`, `parse_bs_folder`
- **Status:** Fixed — the time digits are zero-padded to 4 before `strptime`
- **Symptom:** Brightspace writes times without the hour's leading zero
  (`105 PM`). `strptime("%I%M")` greedily reads that as hour `10`, minute `5`,
  so 1:05 PM became 10:05 PM (`100 PM` → 22:00, `115 AM` → 11:05).
- **Impact:** wrong submission dates in folder names/`tags.json`, and wrong
  attempt ordering, so an earlier attempt could count as the newest.
- **Evidence:** after the fix, `100 PM`→13-00, `105 PM`→13-05, `115 AM`→01-15,
  `1151 PM`→23-51, `1200 AM`→00-00.

---

## Design limitations (not defects — working as coded, just worth knowing)

- **No quoting/escaping in `command`** — split with `str.split(" ")`, so any
  path or argument containing a space breaks. Keep paths and args
  space-free.
- **`passout` mode joins all output lines with nothing between them**
  (`.replace("\n", "")` strips *every* newline, not just leading/trailing
  whitespace) — multi-line output becomes one run-together string.
- **The Blackboard `Name:` line parser assumes a trailing `(username)`-style
  token to discard** (`" ".join(line[6:].split(' ')[:-1])` drops the last
  whitespace-separated token unconditionally) — if a given export's line
  doesn't have one, this silently truncates the real last name instead.
