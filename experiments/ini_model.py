#!/usr/bin/env python3
"""Reference model of inih's ini_parse_stream(): the test oracle for the new test cases.

Given an input file (bytes) and a configuration (the 18 options of csm.yaml), it predicts
exactly what the test driver drivers/csm_driver.c prints (the callback trace) and the value
ini_parse returns. Because the prediction is computed per configuration, one test input can be
checked in every configuration of a covering array.

How it was written
  The model follows the reading and parsing steps of ini.c (buffer sizes, realloc growth,
  discarding of overlong lines, comment and section rules, handler return values), so that
  line numbers and error codes match exactly. It is validated against the real library by
  validate_model.py: with mode="code" it must reproduce the real output on thousands of random
  (configuration, input) pairs.

Where it deliberately differs from the code (mode="spec", used as the oracle)
  D1  An overlong line is discarded up to and including its newline, and the next line is
      parsed normally ("discard till end of line", ini.c line 165). The code instead looks for
      the newline with strlen(), so a NUL byte in the discarded part hides the newline and the
      next line is swallowed too.                                       -> detects bug F1
  D2  A continuation line is reported under the same name as the line it continues
      ("ini_parse() will call the handler with the same name for each subsequent line",
      ini.h line 105). The code stores that name in a buffer of INI_MAX_NAME bytes, so long
      names come back shortened, and with INI_MAX_NAME=1 continuations stop working.
                                                                      -> detects F2 and F3
Everything else is identical in both modes.
"""

from __future__ import annotations

SPACE = b" \t\n\v\f\r"
BOM = b"\xef\xbb\xbf"


class _Reader:
    """fgets() / ini_reader_string(): read at most n-1 bytes, stop after a newline."""

    def __init__(self, data: bytes):
        self.data, self.pos = data, 0

    def read(self, n: int) -> bytes | None:
        if self.pos >= len(self.data) or n < 2:
            return None
        end = min(self.pos + n - 1, len(self.data))
        nl = self.data.find(b"\n", self.pos, end)
        if nl != -1:
            end = nl + 1
        chunk = self.data[self.pos:end]
        self.pos = end
        return chunk


def _strlen(b: bytes) -> int:
    i = b.find(b"\0")
    return len(b) if i == -1 else i


def _lskip(b: bytes) -> bytes:
    i = 0
    while i < len(b) and b[i] in SPACE:
        i += 1
    return b[i:]


def _rstrip(b: bytes) -> bytes:
    i = len(b)
    while i > 0 and b[i - 1] in SPACE:
        i -= 1
    return b[:i]


class Config:
    def __init__(self, cfg: dict):
        g = lambda k: cfg[k]  # noqa: E731
        self.lineno_param = g("INI_HANDLER_LINENO") == 1
        self.multiline = g("INI_ALLOW_MULTILINE") == 1
        self.bom = g("INI_ALLOW_BOM") == 1
        self.start_prefixes = g("INI_START_COMMENT_PREFIXES").encode("latin-1")
        self.inline = g("INI_ALLOW_INLINE_COMMENTS") == 1
        self.inline_prefixes = g("INI_INLINE_COMMENT_PREFIXES").encode("latin-1")
        self.stack = g("INI_USE_STACK") == 1
        self.max_line = g("INI_MAX_LINE")
        self.max_section = g("INI_MAX_SECTION")
        self.max_name = g("INI_MAX_NAME")
        self.realloc = g("INI_ALLOW_REALLOC") == 1 and not self.stack
        self.initial = g("INI_INITIAL_ALLOC")
        self.stop = g("INI_STOP_ON_FIRST_ERROR") == 1
        self.new_section_cb = g("INI_CALL_HANDLER_ON_NEW_SECTION") == 1
        self.no_value = g("INI_ALLOW_NO_VALUE") == 1
        self.api = g("api_entry_point")
        self.policy = g("handler_return_policy")


def _find(c: Config, s: bytes, chars: bytes | None) -> int:
    """ini_find_chars_or_comment(): index of the first char in `chars` or inline comment."""
    i, was_space = 0, False
    while i < len(s):
        ch = s[i]
        if chars is not None and ch in chars:
            break
        if c.inline and was_space and ch in c.inline_prefixes:
            break
        was_space = ch in SPACE
        i += 1
    return i


def run(data: bytes, cfg: dict, mode: str = "spec", fail_malloc: bool = False,
        fail_realloc: bool = False) -> tuple[list[str], int]:
    """Return (driver trace lines, return value of ini_parse) for one input and configuration."""
    c = Config(cfg)
    spec = mode == "spec"
    out: list[bytes] = []
    prev_printed = [b""]

    if c.api == "ini_parse_string":            # zero-terminated string API: input ends at first NUL
        data = data[:_strlen(data)]
    if not c.stack and fail_malloc:
        return [], -2

    def handler(lineno: int, section: bytes, name: bytes | None, value: bytes | None) -> bool:
        # mirrors dumper() in drivers/csm_driver.c (Prev_section is char[50])
        if name is None or section != prev_printed[0]:
            out.append(b"... [" + section + b"]")
            prev_printed[0] = section[:49]
        if name is None:
            return c.policy != "reject_all"
        line = b"... " + name + ((b"=" + value) if value is not None else b"") + b";"
        if c.lineno_param:
            line += b"  line " + str(lineno).encode()
        out.append(line)
        if c.policy == "reject_all":
            return False
        if value is None or c.policy == "accept_all":
            return True
        return not (name == b"user" and value == b"parse_error")

    rd = _Reader(data)
    max_line = c.max_line if c.stack else c.initial
    section, prev_name = b"", b""
    lineno = error = 0
    while True:
        buf = rd.read(max_line)
        if buf is None:
            break
        line = buf
        offset = _strlen(line)
        if c.realloc:
            while max_line < c.max_line and offset == max_line - 1 and line[offset - 1:offset] != b"\n":
                max_line = min(max_line * 2, c.max_line)
                if fail_realloc:
                    return [o.decode("utf-8", "replace") for o in out], -2
                more = rd.read(max_line - offset)
                if more is None:
                    break
                line = line[:offset] + more
                offset += _strlen(more)
        lineno += 1
        if offset == max_line - 1 and line[offset - 1:offset] != b"\n":
            while True:                                  # discard the rest of an overlong line
                chunk = rd.read(16)
                if chunk is None:
                    break
                if not error:
                    error = lineno
                if spec:
                    if chunk.endswith(b"\n"):            # D1
                        break
                else:
                    n = _strlen(chunk)
                    if n > 0 and chunk[n - 1:n] == b"\n":
                        break
        content = line[:offset]
        lead = 3 if (c.bom and lineno == 1 and content[:3] == BOM) else 0
        body = content[lead:]
        stripped = _rstrip(_lskip(body))
        skipped = lead + (len(body) - len(_lskip(body)))
        first = stripped[:1]

        if first == b"" or first in c.start_prefixes:
            pass                                         # start-of-line comment (or blank line)
        elif c.multiline and prev_name and stripped and skipped > 0:
            text = stripped
            if c.inline:
                text = _rstrip(text[:_find(c, text, None)])
            if not handler(lineno, section, prev_name, text) and not error:
                error = lineno
        elif first == b"[":
            rest = stripped[1:]
            i = _find(c, rest, b"]")
            if i < len(rest) and rest[i:i + 1] == b"]":
                section = rest[:i][:c.max_section - 1]
                prev_name = b""
                if c.new_section_cb and not handler(lineno, section, None, None) and not error:
                    error = lineno
            elif not error:
                error = lineno
        else:
            i = _find(c, stripped, b"=:")
            if i < len(stripped) and stripped[i:i + 1] in (b"=", b":"):
                name = _rstrip(stripped[:i])
                value = stripped[i + 1:]
                if c.inline:
                    value = value[:_find(c, value, None)]
                value = _rstrip(_lskip(value))
                if c.multiline:
                    prev_name = name if spec else name[:c.max_name - 1]       # D2
                if not handler(lineno, section, name, value) and not error:
                    error = lineno
            elif c.no_value:
                name = _rstrip(stripped[:i])
                if c.multiline:
                    prev_name = name if spec else name[:c.max_name - 1]       # D2
                if not handler(lineno, section, name, None) and not error:
                    error = lineno
            elif not error:
                error = lineno
        if c.stop and error:
            break
    return [o.decode("utf-8", "replace") for o in out], error
