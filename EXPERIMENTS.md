# Experiments: existing vs new tests, default configuration vs covering arrays

Subject: [inih](https://github.com/benhoyt/inih) @ `611ab51`, a C library that reads `.ini` files and has 16 compile-time options and 2 runtime options (see `csm.yaml`). Every number on this page is generated from the experiment outputs by `experiments/report.py`.

## 1. What was asked

| Scenario | Tests | Configurations |
|---|---|---|
| 1 | existing test suite | default configuration (one configuration) |
| 2 | existing test suite + newly generated tests | default configuration |
| 3 | existing test suite | every configuration of a 2-way and of a 3-way covering array |
| 4 | existing test suite + newly generated tests | every configuration of a 2-way and of a 3-way covering array |

…and: *generate test cases that cover the interesting interactions not covered by the default configuration.*

## 2. Results at a glance

Coverage is measured against **all code that exists in at least one configuration**: 139 lines, 124 branch outcomes, 10 functions of `ini.c`. The default build alone contains only 110 of those lines; the rest is switched off by compile-time options. *Setting pairs / triples tested* = the share of all valid combinations of 2 (1,209) or 3 (17,681) option values that some test actually ran with.

| # | Tests | Configurations | Builds | Test runs | Statement | Branch | Function | Setting pairs tested | Setting triples tested | Bugs found |
|---|---|---|---|---|---|---|---|---|---|---|
| **1** | Existing tests | Default configuration (1) | 1 | 21 | 74.1% | 56.5% | 100.0% | 16.8% | 6.8% | **none** |
| **2** | Existing + new tests | Default configuration (1) | 1 | 40 | 79.1% | 67.7% | 100.0% | 16.8% | 6.8% | **F1, F2** |
| **3a** | Existing tests | 2-way covering array (28) | 28 | 532 | 95.0% | 82.3% | 100.0% | 88.1% | 63.5% | **none** |
| **3b** | Existing tests | 3-way covering array (147) | 147 | 2,775 | 95.0% | 82.3% | 100.0% | 88.1% | 82.0% | **none** |
| **4a** | Existing + new tests | 2-way covering array (28) | 28 | 1,076 | 100.0% | 93.5% | 100.0% | 100.0% | 74.0% | **F1, F2, F3** |
| **4b** | Existing + new tests | 3-way covering array (147) | 147 | 5,640 | 100.0% | 93.5% | 100.0% | 100.0% | 100.0% | **F1, F2, F3** |

**In one sentence each:**

- **Default configuration, existing tests (1):** 74.1% of the code and 16.8% of setting pairs; no bugs found.
- **Adding the new tests on the default configuration (2):** a little more code (79.1%) and two bugs (F1, F2), but the same settings, because the configuration does not change.
- **Covering arrays with the existing tests (3):** much more code (95.0%), but **no bugs**: the existing tests have expected outputs only for the developers' own configurations, so in the new configurations they can only notice crashes, and there were none. They also cannot vary the two runtime options, so at most 88.1% of setting pairs get tested.
- **Covering arrays with existing + new tests (4):** **100.0% of the code**, 100% of setting pairs (and of triples with the 3-way array), and **all three bugs**; F3 only shows up in configurations the default never uses.

## 3. Step 1: what the default configuration cannot reach

Running the existing tests on the default configuration executes 103 of the 139 lines. The 36 lines it misses, and the settings that the 3-way run needed to reach them (the settings shared by every configuration that executed the line):

| Lines | Function | In the default build? | Needs | Reached by new tests on default? | Reached in scenario 3? | Reached in scenario 4? |
|---|---|---|---|---|---|---|
| 75-76 | `ini_find_chars_or_comment` | no (compiled out) | `INI_ALLOW_INLINE_COMMENTS=0`, `INI_INLINE_COMMENT_PREFIXES=;` | **no** | yes | yes |
| 104, 129-130, 266 | `ini_parse_stream` | no (compiled out) | `INI_USE_STACK=0` | **no** | yes | yes |
| 131 | `ini_parse_stream` | no (compiled out) | `INI_CUSTOM_ALLOCATOR=1`, `INI_USE_STACK=0` | **no** | **no** | yes |
| 146-152, 156-157, 159 | `ini_parse_stream` | no (compiled out) | `INI_ALLOW_REALLOC=1`, `INI_USE_STACK=0` | **no** | yes | yes |
| 153-154 | `ini_parse_stream` | no (compiled out) | `INI_ALLOW_REALLOC=1`, `INI_CUSTOM_ALLOCATOR=1`, `INI_USE_STACK=0` | **no** | **no** | yes |
| 158 | `ini_parse_stream` | no (compiled out) | `INI_ALLOW_REALLOC=1`, `INI_USE_STACK=0` | **no** | **no** | yes |
| 167-172 | `ini_parse_stream` | yes | special input only | yes | yes | yes |
| 199 | `ini_parse_stream` | yes | `INI_ALLOW_MULTILINE=1`, `handler_return_policy=reject_flagged` | yes | **no** | yes |
| 212 | `ini_parse_stream` | no (compiled out) | `INI_CALL_HANDLER_ON_NEW_SECTION=1` | **no** | yes | yes |
| 213 | `ini_parse_stream` | no (compiled out) | `INI_CALL_HANDLER_ON_NEW_SECTION=1`, `handler_return_policy=reject_all` | **no** | **no** | yes |
| 245-246, 250 | `ini_parse_stream` | no (compiled out) | `INI_ALLOW_NO_VALUE=1` | **no** | yes | yes |
| 248 | `ini_parse_stream` | no (compiled out) | `INI_ALLOW_MULTILINE=1`, `INI_ALLOW_NO_VALUE=1` | **no** | yes | yes |
| 251 | `ini_parse_stream` | no (compiled out) | `INI_ALLOW_NO_VALUE=1`, `handler_return_policy=reject_all` | **no** | **no** | yes |
| 260-261 | `ini_parse_stream` | no (compiled out) | `INI_STOP_ON_FIRST_ERROR=1` | **no** | yes | yes |

So the gap has two parts: code that **only exists in other configurations** (most rows: the heap buffer, buffer growth, keys without values, stop-on-error, section callbacks), and code that needs a **special input together with** a setting (allocation failures, a rejected continuation line, overlong lines). The new tests target both, as inputs that are meaningful in every configuration.

## 4. Step 2: the new test cases

15 tests (21 input files), written by Claude (claude-opus-5-5) acting as the test-generation agent, each aimed at one of the high-risk interaction groups of `csm.yaml` that the default configuration does not exercise. Each test is an input file only; its expected result is computed for every configuration by the reference model (section 5). The table shows what happened to each in the 3-way run (147 configurations).

| Test | What it does | Targets | 3-way run: pass / fail |
|---|---|---|---|
| **N01** `n01_line_length_ladder.ini` | **Line-length ladder.** Lines of 2 to 300 characters, dense around every buffer size in the model (2, 5, 20, 200, 256). Which lines fit, which are cut and reported as errors, and how a heap buffer grows all depend on the buffer options together. | line buffer (stack/heap, growth, sizes); input reader × buffer growth | 147 / 0 |
| **N02** `n02_line_length_ladder_crlf.ini` | **Line-length ladder, Windows line endings.** Same ladder with \r\n endings: the extra \r byte moves every boundary by one. | line buffer (stack/heap, growth, sizes) | 147 / 0 |
| **N03** `n03a_eof_len3.ini` | **Last line without newline (3 characters).** File ends without a newline exactly at a buffer boundary (3 = 5-2), so the reader returns end-of-file inside the growth/discard logic. | line buffer (stack/heap, growth, sizes); input reader × buffer growth | 147 / 0 |
| **N03** `n03b_eof_len4.ini` | **↳ Last line without newline (4 characters).** As above, 4 = 5-1. | line buffer (stack/heap, growth, sizes); input reader × buffer growth | 147 / 0 |
| **N03** `n03c_eof_len18.ini` | **↳ Last line without newline (18 characters).** As above, 18 = 20-2. | line buffer (stack/heap, growth, sizes); input reader × buffer growth | 147 / 0 |
| **N03** `n03d_eof_len19.ini` | **↳ Last line without newline (19 characters).** As above, 19 = 20-1. | line buffer (stack/heap, growth, sizes); input reader × buffer growth | 147 / 0 |
| **N04** `n04_nul_after_overlong.ini` | **Overlong lines ending in a NUL byte.** Two lines of 300 and 301 characters whose last byte before the newline is NUL, each followed by a short valid line. The valid lines must still be read. Two lengths so that for every buffer size at least one line puts the NUL in the last discarded chunk. | line buffer (stack/heap, growth, sizes); input reader × buffer growth | 102 / 45 |
| **N05** `n05_continuation_name_lengths.ini` | **Multi-line values under keys of many lengths.** Keys of 1, 7, 8, 9, 49, 50, 51 and 60 characters, each continued on an indented line. Every continuation must be reported under the same key. | multi-line values × comments × name size | 95 / 52 |
| **N06** `n06_continuation_comments.ini` | **Continuation lines with comments.** Continuations that contain inline comments, indented lines that start with ';' or '#', a comment without a space before it, and a tab-indented continuation. | multi-line values × comments × name size; comment characters | 126 / 21 |
| **N07** `n07_comment_prefix_matrix.ini` | **Comment characters everywhere.** ';' and '#' at line start, after a value with and without a space, inside a section header, and lines that are only a comment after '='. | comment characters | 147 / 0 |
| **N08** `n08a_bom_then_hash_comment.ini` | **Byte-order mark followed by a '#' comment.** Whether line 1 is a comment depends on BOM handling and on which characters start comments. | byte-order mark × comments | 147 / 0 |
| **N08** `n08b_bom_then_key.ini` | **↳ Byte-order mark followed by a key.** With BOM handling off, the three BOM bytes become part of the key name. | byte-order mark × comments | 147 / 0 |
| **N08** `n08c_partial_bom.ini` | **↳ Only two of the three BOM bytes.** A partial byte-order mark must not be skipped. | byte-order mark × comments | 147 / 0 |
| **N08** `n08d_bom_then_semicolon_comment.ini` | **↳ Byte-order mark followed by a ';' comment.** As N08a with ';'. | byte-order mark × comments | 147 / 0 |
| **N09** `n09_no_value_lines.ini` | **Keys without values.** Name-only lines (with and without a comment), a continuation of a name-only line, a line the callback rejects, and lines after it. | keys without values; error handling × callback answer | 136 / 11 |
| **N10** `n10_error_flow.ini` | **Several errors in one file.** An unclosed section, a line without '=', a rejected value, and repeated sections. The reported error line and where parsing stops depend on three options. | error handling × callback answer | 147 / 0 |
| **N11** `n11_section_name_lengths.ini` | **Section names of many lengths.** Section names of 0, 1, 7, 8, 9, 49, 50, 51 and 250 characters. Each is cut to INI_MAX_SECTION-1; the longest also interacts with the line-buffer size. | line buffer (stack/heap, growth, sizes) | 147 / 0 |
| **N12** `n12_repeated_sections.ini` | **Repeated and empty sections.** The same section opened several times, and sections with no keys, so the section callback and its return value matter. | error handling × callback answer | 147 / 0 |
| **N13** `n13_malloc_fails.ini` | **Memory allocation fails.** Run by a driver whose ini_malloc always fails (only in configurations with the custom allocator): the parser must return -2 without calling the program. | custom memory allocator | 41 / 0 (only in custom-allocator configurations) |
| **N14** `n14_realloc_fails.ini` | **Buffer growth fails.** Run by a driver whose ini_realloc always fails (custom allocator with realloc): when a line needs a bigger buffer the parser must free memory and return -2. | custom memory allocator; line buffer (stack/heap, growth, sizes) | 31 / 0 (only in custom-allocator configurations) |
| **N15** `n15_rejected_continuation.ini` | **The program rejects a continuation line.** The continuation of key 'user' carries the value the callback rejects (parse_error), so the error is raised on the continuation line itself. Added after the first run showed that no test reached this error path (ini.c line 199). | multi-line values × comments × name size; error handling × callback answer | 126 / 21 |

**Feedback loop.** The first run used N01–N14 and reached 138/139 lines in scenario 4. The missing line (`ini.c` 199: the error raised when the program rejects a *continuation* line) pointed to an untested interaction (multi-line values × callback answer), so N15 was added and everything was run again. All numbers on this page are from that second run.

## 5. How results are checked (oracles)

| | Existing tests | New tests |
|---|---|---|
| Expected output | the developers' saved output files, which exist only for their 16 variants | predicted for every configuration by a reference model of inih (`experiments/ini_model.py`) |
| Second check | – | the same input parsed through two different parse functions must give the same result |
| Memory errors | AddressSanitizer + UndefinedBehaviorSanitizer on every run | same |
| Runs with an expected output, 3-way array | 52 of 2,775 | all |

**The reference model is trustworthy.** It follows inih's reading and parsing rules exactly, and was compared with the real compiled library on **18,000 random (configuration, input) pairs across 60 configurations: 0 differences** (`experiments/validate_model.py`). It differs from the code on purpose in two places only, where it follows the documented behaviour:

- **D1:** an overlong line is discarded up to its newline, and the next line is read (`ini.c` line 165 comment).
- **D2:** a continuation line is reported under the same name as the line it continues (`ini.h` line 105).

**Every failure is explained.** Each of the 181 failing test runs was checked: its output is exactly what the code-faithful model predicts, so the failure comes only from D1 or D2 (181/181 explained, 0 unexplained).

## 6. The bugs, and which scenario finds them

| Bug | What goes wrong | 1 | 2 | 3a | 3b | 4a | 4b |
|---|---|---|---|---|---|---|---|
| **F1** | A line ending in a NUL byte that is too long for the buffer makes inih silently drop the next, valid line. | – | found (1 config) | – | – | found (9 configs) | found (45 configs) |
| **F2** | A multi-line value under a long key: the continuation is reported under a shortened, different key. | – | found (1 config) | – | – | found (5 configs) | found (29 configs) |
| **F3** | With `INI_MAX_NAME=1` (an allowed value) multi-line values stop working: continuations are dropped or become errors. | – | – | – | – | found (5 configs) | found (23 configs) |

F1 and F2 need only the right input: the new tests find them even in the default configuration (F2 with a key of 50+ characters). F3 needs a non-default setting (`INI_MAX_NAME=1` with multi-line values on), so only the covering arrays expose it, and only with the new tests, because only they check the output. All three were found earlier in the pilot; this experiment shows **which combination of tests and configurations is needed to find each one**.

## 7. 2-way vs 3-way covering array

| | 2-way | 3-way |
|---|---|---|
| Configurations (= builds) | 28 | 147 |
| Valid combinations to cover | 1,209 pairs | 17,681 triples |
| Run time (build + all tests + coverage + memory checks) | 21.7 s | 117.2 s |
| Statement / branch coverage, scenario 4 | 100.0% / 93.5% | 100.0% / 93.5% |
| Setting triples tested, scenario 4 | 74.0% | 100.0% |
| Bugs found, scenario 4 | F1, F2, F3 | F1, F2, F3 |
| Failing test runs, scenario 4 | 29 | 150 |

For inih, the 2-way array already reaches the same code and finds the same bugs as the 3-way array, at about a fifth of the cost. The 3-way array tests every triple of settings and shows each bug in more configurations, which helps to pin down which settings cause it.

## 8. Code still not covered

Scenario 4 executes every line. 8 branch outcomes are never taken:

| Location | Why |
|---|---|
| `ini.c:75:2` | only in builds with inline comments off, where it is never called with an empty character list |
| `ini.c:124:0` | `assert` failure: only if a programmer passes NULL |
| `ini.c:125:0` | `assert` failure: only if a programmer passes NULL |
| `ini.c:126:0` | `assert` failure: only if a programmer passes NULL |
| `ini.c:171:1` | reachable: a discarded chunk that *starts* with a NUL byte (another path into F1; N04 reaches F1 through a NUL inside the chunk) |
| `ini.c:190:3` | redundant check: empty lines are already treated as comments |
| `ini.c:221:1` | redundant check: empty lines are already treated as comments |
| `ini.c:302:2` | needs a buffer below 2 bytes, outside the allowed range |

## 9. Limits of this experiment

- **Who wrote the tests:** the new tests, the reference model and the bug triage come from the same AI agent session. The model is validated against the real library, but its two deviations (D1, D2) encode our reading of the documentation and should be reviewed by the team.
- **Covering-array generator:** the covering arrays come from the project's built-in generator, not NIST ACTS (the version that supports constraints has to be requested from NIST). The arrays were checked independently for 100% coverage of all valid pairs / triples.
- **Runtime options:** the existing tests cannot use them, because the developers' test programs hard-wire their parse function and callback, so scenario 3 tests those options only at the values the developers chose.
- **One pilot system:** results are for inih only.

## 10. Reproduce

```bash
python3 setup_subject.py                       # inih @ 611ab51 next to the repo
python3 experiments/validate_model.py --configs 60 --inputs 300   # reference model vs real library
python3 experiments/new_tests.py               # write the new test inputs
python3 acts_bridge.py export --csm csm.json --t 2 --relations none --seed none -o experiments/out/ca/inih_t2
python3 acts_bridge.py export --csm csm.json --t 3 --relations none --seed none -o experiments/out/ca/inih_t3
python3 acts_bridge.py generate --map experiments/out/ca/inih_t2.acts.map.json --strategy one-level -o experiments/out/ca/inih_t2.csv
python3 acts_bridge.py generate --map experiments/out/ca/inih_t3.acts.map.json --strategy one-level -o experiments/out/ca/inih_t3.csv
python3 experiments/run_experiments.py         # default, 2-way, 3-way (about 2.5 minutes)
python3 experiments/analyze_experiments.py && python3 experiments/report.py
```

Or simply `experiments/run_all.sh`.
