#!/usr/bin/env python3
"""The new test cases (suite N): inputs aimed at interactions the default configuration misses.

Each test is an INI input file plus metadata: the high-risk interaction group(s) it targets
(csm.yaml, interaction_groups), the options involved, and what it exercises. The expected
result is NOT written here: it depends on the configuration, so run_experiments.py computes it
for every configuration with the reference model (ini_model.py).

Written by Claude (claude-opus-5-5) acting as the test-generation agent, 15 Dec 2026, from the
list of code regions and option interactions that the default configuration cannot exercise
(see EXPERIMENTS.md, section 3).

  python3 experiments/new_tests.py       # writes experiments/new_tests/*.ini and manifest.json
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "new_tests"
BOM = b"\xef\xbb\xbf"


def ladder(lengths, eol=b"\n") -> bytes:
    lines = [b"[lines]"]
    for n in lengths:
        if n < 5:
            lines.append((b"a=" + b"v" * (n - 2)))
        else:
            lines.append(b"L%03d=" % n + b"v" * (n - 5))
    lines.append(b"end=1")
    return eol.join(lines) + eol


LADDER = [2, 3, 4, 5, 6, 7, 8, 9, 10, 14, 15, 16, 17, 18, 19, 20, 21, 36, 37, 38, 39, 40, 41,
          196, 197, 198, 199, 200, 201, 252, 253, 254, 255, 256, 300]

TESTS = [
    {
        "id": "N01", "file": "n01_line_length_ladder.ini", "groups": ["G_heap_buffer", "G_reader_buffer"],
        "options": ["INI_USE_STACK", "INI_ALLOW_REALLOC", "INI_INITIAL_ALLOC", "INI_MAX_LINE", "api_entry_point"],
        "title": "Line-length ladder",
        "what": "Lines of 2 to 300 characters, dense around every buffer size in the model (2, 5, 20, 200, 256). "
                "Which lines fit, which are cut and reported as errors, and how a heap buffer grows "
                "all depend on the buffer options together.",
        "data": ladder(LADDER),
    },
    {
        "id": "N02", "file": "n02_line_length_ladder_crlf.ini", "groups": ["G_heap_buffer"],
        "options": ["INI_USE_STACK", "INI_ALLOW_REALLOC", "INI_INITIAL_ALLOC", "INI_MAX_LINE"],
        "title": "Line-length ladder, Windows line endings",
        "what": "Same ladder with \\r\\n endings: the extra \\r byte moves every boundary by one.",
        "data": ladder(LADDER, b"\r\n"),
    },
    {
        "id": "N03", "file": "n03a_eof_len3.ini", "groups": ["G_heap_buffer", "G_reader_buffer"],
        "options": ["INI_USE_STACK", "INI_ALLOW_REALLOC", "INI_INITIAL_ALLOC", "INI_MAX_LINE", "api_entry_point"],
        "title": "Last line without newline (3 characters)",
        "what": "File ends without a newline exactly at a buffer boundary (3 = 5-2), so the reader returns "
                "end-of-file inside the growth/discard logic.",
        "data": b"[s]\nk=v",
    },
    {
        "id": "N03", "file": "n03b_eof_len4.ini", "groups": ["G_heap_buffer", "G_reader_buffer"],
        "options": ["INI_USE_STACK", "INI_ALLOW_REALLOC", "INI_INITIAL_ALLOC", "INI_MAX_LINE", "api_entry_point"],
        "title": "Last line without newline (4 characters)", "what": "As above, 4 = 5-1.",
        "data": b"[s]\nk=vv",
    },
    {
        "id": "N03", "file": "n03c_eof_len18.ini", "groups": ["G_heap_buffer", "G_reader_buffer"],
        "options": ["INI_USE_STACK", "INI_ALLOW_REALLOC", "INI_INITIAL_ALLOC", "INI_MAX_LINE", "api_entry_point"],
        "title": "Last line without newline (18 characters)", "what": "As above, 18 = 20-2.",
        "data": b"[s]\nk=" + b"v" * 16,
    },
    {
        "id": "N03", "file": "n03d_eof_len19.ini", "groups": ["G_heap_buffer", "G_reader_buffer"],
        "options": ["INI_USE_STACK", "INI_ALLOW_REALLOC", "INI_INITIAL_ALLOC", "INI_MAX_LINE", "api_entry_point"],
        "title": "Last line without newline (19 characters)", "what": "As above, 19 = 20-1.",
        "data": b"[s]\nk=" + b"v" * 17,
    },
    {
        "id": "N04", "file": "n04_nul_after_overlong.ini", "groups": ["G_heap_buffer", "G_reader_buffer"],
        "options": ["INI_MAX_LINE", "INI_INITIAL_ALLOC", "INI_ALLOW_REALLOC", "api_entry_point"],
        "title": "Overlong lines ending in a NUL byte",
        "what": "Two lines of 300 and 301 characters whose last byte before the newline is NUL, each "
                "followed by a short valid line. The valid lines must still be read. Two lengths so that "
                "for every buffer size at least one line puts the NUL in the last discarded chunk.",
        "data": b"[s]\nlong1=" + b"x" * 293 + b"\0\nafter1=ok\nlong2=" + b"y" * 294 + b"\0\nafter2=ok\nlast=1\n",
        "contains_nul": True,
    },
    {
        "id": "N05", "file": "n05_continuation_name_lengths.ini", "groups": ["G_continuation"],
        "options": ["INI_ALLOW_MULTILINE", "INI_MAX_NAME"],
        "title": "Multi-line values under keys of many lengths",
        "what": "Keys of 1, 7, 8, 9, 49, 50, 51 and 60 characters, each continued on an indented line. "
                "Every continuation must be reported under the same key.",
        "data": b"[s]\n" + b"".join(b"%s = first\n  second\n" % (b"k" * n) for n in (1, 7, 8, 9, 49, 50, 51, 60)),
    },
    {
        "id": "N06", "file": "n06_continuation_comments.ini", "groups": ["G_continuation", "G_comment_prefixes"],
        "options": ["INI_ALLOW_MULTILINE", "INI_ALLOW_INLINE_COMMENTS", "INI_INLINE_COMMENT_PREFIXES",
                    "INI_START_COMMENT_PREFIXES"],
        "title": "Continuation lines with comments",
        "what": "Continuations that contain inline comments, indented lines that start with ';' or '#', "
                "a comment without a space before it, and a tab-indented continuation.",
        "data": (b"[s]\nkey = first ; c1\n  second ; c2\n  third #c3\n  ;indented semicolon\n"
                 b"  #indented hash\n  fourth;nospace\n\ttab_cont\nother = x\n"),
    },
    {
        "id": "N07", "file": "n07_comment_prefix_matrix.ini", "groups": ["G_comment_prefixes"],
        "options": ["INI_START_COMMENT_PREFIXES", "INI_ALLOW_INLINE_COMMENTS", "INI_INLINE_COMMENT_PREFIXES"],
        "title": "Comment characters everywhere",
        "what": "';' and '#' at line start, after a value with and without a space, inside a section header, "
                "and lines that are only a comment after '='.",
        "data": (b"; semi comment\n# hash comment\n[sec] ; c\na = 1 ; inline semi\nb = 2 # inline hash\n"
                 b"c = 3;nospace\nd = 4 #\ne = ; only comment\n#f = hidden\n;g = hidden\nh = a;b #c ;d\n"
                 b"[sec2 #c]\ni = 5\n"),
    },
    {
        "id": "N08", "file": "n08a_bom_then_hash_comment.ini", "groups": ["G_bom_comment"],
        "options": ["INI_ALLOW_BOM", "INI_START_COMMENT_PREFIXES"],
        "title": "Byte-order mark followed by a '#' comment",
        "what": "Whether line 1 is a comment depends on BOM handling and on which characters start comments.",
        "data": BOM + b"# comment\n[s]\nk=v\n",
    },
    {
        "id": "N08", "file": "n08b_bom_then_key.ini", "groups": ["G_bom_comment"],
        "options": ["INI_ALLOW_BOM"], "title": "Byte-order mark followed by a key",
        "what": "With BOM handling off, the three BOM bytes become part of the key name.",
        "data": BOM + b"k=v\n[s]\nx=1\n",
    },
    {
        "id": "N08", "file": "n08c_partial_bom.ini", "groups": ["G_bom_comment"],
        "options": ["INI_ALLOW_BOM"], "title": "Only two of the three BOM bytes",
        "what": "A partial byte-order mark must not be skipped.",
        "data": b"\xef\xbbk=v\n[s]\nx=1\n",
    },
    {
        "id": "N08", "file": "n08d_bom_then_semicolon_comment.ini", "groups": ["G_bom_comment"],
        "options": ["INI_ALLOW_BOM", "INI_START_COMMENT_PREFIXES"],
        "title": "Byte-order mark followed by a ';' comment", "what": "As N08a with ';'.",
        "data": BOM + b";comment\nk=v\n",
    },
    {
        "id": "N09", "file": "n09_no_value_lines.ini", "groups": ["G_no_value", "G_error_flow"],
        "options": ["INI_ALLOW_NO_VALUE", "INI_ALLOW_MULTILINE", "handler_return_policy", "INI_STOP_ON_FIRST_ERROR"],
        "title": "Keys without values",
        "what": "Name-only lines (with and without a comment), a continuation of a name-only line, a line the "
                "callback rejects, and lines after it.",
        "data": (b"[s]\nflag\nflag2 ; comment\n  continued_flag\nuser = parse_error\nafter = 1\n"
                 b"colon_only:\n=\nlast = 2\n"),
    },
    {
        "id": "N10", "file": "n10_error_flow.ini", "groups": ["G_error_flow"],
        "options": ["INI_STOP_ON_FIRST_ERROR", "handler_return_policy", "INI_CALL_HANDLER_ON_NEW_SECTION"],
        "title": "Several errors in one file",
        "what": "An unclosed section, a line without '=', a rejected value, and repeated sections. The "
                "reported error line and where parsing stops depend on three options.",
        "data": (b"[first]\na = 1\n[bad\nb = 2\nnoseparator\n[second]\nuser = parse_error\nc = 3\n"
                 b"[second]\nd = 4\n"),
    },
    {
        "id": "N11", "file": "n11_section_name_lengths.ini", "groups": ["G_heap_buffer"],
        "options": ["INI_MAX_SECTION", "INI_MAX_LINE"],
        "title": "Section names of many lengths",
        "what": "Section names of 0, 1, 7, 8, 9, 49, 50, 51 and 250 characters. Each is cut to "
                "INI_MAX_SECTION-1; the longest also interacts with the line-buffer size.",
        "data": b"".join(b"[%s]\nk%d=v\n" % (b"S" * n, n) for n in (0, 1, 7, 8, 9, 49, 50, 51, 250)),
    },
    {
        "id": "N12", "file": "n12_repeated_sections.ini", "groups": ["G_error_flow"],
        "options": ["INI_CALL_HANDLER_ON_NEW_SECTION", "handler_return_policy", "INI_STOP_ON_FIRST_ERROR"],
        "title": "Repeated and empty sections",
        "what": "The same section opened several times, and sections with no keys, so the section callback "
                "and its return value matter.",
        "data": b"[a]\nx=1\n[a]\n[b]\n[a]\ny=2\n[]\nz=3\n",
    },
    {
        "id": "N15", "file": "n15_rejected_continuation.ini", "groups": ["G_continuation", "G_error_flow"],
        "options": ["INI_ALLOW_MULTILINE", "handler_return_policy", "INI_STOP_ON_FIRST_ERROR"],
        "title": "The program rejects a continuation line",
        "what": "The continuation of key 'user' carries the value the callback rejects (parse_error), so "
                "the error is raised on the continuation line itself. Added after the first run showed that "
                "no test reached this error path (ini.c line 199).",
        "data": b"[s]\nuser = ok\n  parse_error\nafter = 1\n",
    },
    {
        "id": "N13", "file": "n13_malloc_fails.ini", "groups": ["G_custom_alloc"],
        "options": ["INI_USE_STACK", "INI_CUSTOM_ALLOCATOR"],
        "title": "Memory allocation fails",
        "what": "Run by a driver whose ini_malloc always fails (only in configurations with the custom "
                "allocator): the parser must return -2 without calling the program.",
        "data": b"[s]\nk=v\n", "driver": "new_tests_failmalloc",
    },
    {
        "id": "N14", "file": "n14_realloc_fails.ini", "groups": ["G_custom_alloc", "G_heap_buffer"],
        "options": ["INI_USE_STACK", "INI_CUSTOM_ALLOCATOR", "INI_ALLOW_REALLOC", "INI_INITIAL_ALLOC"],
        "title": "Buffer growth fails",
        "what": "Run by a driver whose ini_realloc always fails (custom allocator with realloc): when a line "
                "needs a bigger buffer the parser must free memory and return -2.",
        "data": b"[s]\nk=" + b"v" * 40 + b"\nz=1\n", "driver": "new_tests_failrealloc",
    },
]


def main() -> int:
    OUT.mkdir(exist_ok=True)
    manifest = []
    for t in TESTS:
        (OUT / t["file"]).write_bytes(t["data"])
        m = {k: v for k, v in t.items() if k != "data"}
        m.setdefault("driver", "new_tests")
        m["bytes"] = len(t["data"])
        m["lines"] = t["data"].count(b"\n") + (0 if t["data"].endswith(b"\n") else 1)
        manifest.append(m)
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(f"{len(manifest)} test inputs ({len({t['id'] for t in TESTS})} tests) written to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
