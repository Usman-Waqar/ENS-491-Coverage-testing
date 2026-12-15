#!/usr/bin/env python3
"""Check that the reference model (ini_model.py, mode="code") reproduces the real inih exactly.

For N random valid configurations (all 18 options, drawn from csm.yaml's test values) it compiles
inih + drivers/csm_driver.c, runs M random INI inputs through it, and compares the printed trace
and the return value with the model's prediction. Any mismatch means the model is wrong, so the
oracle could not be trusted. Writes experiments/out/model_validation.json.

  python3 experiments/validate_model.py [--configs 40] [--inputs 150] [--seed 1]
"""

from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WS = HERE.parent
sys.path.insert(0, str(WS))
sys.path.insert(0, str(HERE))

import build_and_test as bt  # noqa: E402
import csm_model as cm  # noqa: E402
import ini_model  # noqa: E402
import validate_constraints as vc  # noqa: E402

PIECES = [b"[sec]", b"[s]", b"[a b]", b"[x ;c]", b"[noclose", b"[]", b"[" + b"S" * 60 + b"]",
          b"k=v", b"key = value", b"name: val", b"a=b ;c", b"a=b #c", b"a=b;c", b"=empty", b"x=",
          b"user = parse_error", b"noequals", b"; comment", b"# comment", b"  continued", b"\tcont ;x",
          b"  #indented", b"", b"   ", b"long" + b"n" * 55 + b"=v", b"k=" + b"z" * 25, b"k=" + b"y" * 250,
          b"\xef\xbb\xbfk=v", b"a = b = c", b"a : b", b"a=b\r", b"k=nul\0tail"]


def random_input(rng: random.Random) -> bytes:
    lines = [rng.choice(PIECES) for _ in range(rng.randint(1, 9))]
    if rng.random() < 0.3:
        lines.insert(0, b"\xef\xbb\xbf" + rng.choice(PIECES))
    data = b"\n".join(lines)
    if rng.random() < 0.8:
        data += b"\n"
    return data


def parse_output(text: str) -> dict:
    cases, block = {}, []
    for ln in text.splitlines():
        m = re.match(r"^(?!\.\.\. )(.+?): e=(-?\d+) user=", ln)
        if m:
            cases[m.group(1)] = (block, int(m.group(2)))
            block = []
        else:
            block.append(ln)
    return cases


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", type=int, default=40)
    ap.add_argument("--inputs", type=int, default=150)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    csm = cm.load_csm(WS / "csm.json")
    subject = (WS / csm.data["system"]["local_path"]).resolve()
    configs = [csm.defaults()] + vc.sample_random(csm, a.configs - 1, seed=a.seed)
    total, mismatches, examples = 0, 0, []
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for ci, cfg in enumerate(configs):
            full, _ = vc.complete(csm, cfg)
            defines = bt.macro_flags(csm, full)
            exe = td / f"drv{ci}"
            extra = [str(WS / "drivers/alloc_shim.c")] if full["INI_CUSTOM_ALLOCATOR"] == 1 else []
            subprocess.run(["gcc", "-O0", f"-I{subject}", *defines, str(subject / "ini.c"),
                            str(WS / "drivers/csm_driver.c"), *extra, "-o", str(exe)], check=True,
                           capture_output=True)
            files = []
            for k in range(a.inputs):
                p = td / f"in{ci}_{k}.ini"
                p.write_bytes(random_input(rng))
                files.append(p)
            r = subprocess.run([str(exe), "--api", full["api_entry_point"], "--handler",
                                full["handler_return_policy"], "--", *[f.name for f in files]],
                               cwd=td, capture_output=True)
            got = parse_output(r.stdout.decode("utf-8", "replace"))
            for f in files:
                total += 1
                exp_lines, exp_e = ini_model.run(f.read_bytes(), full, mode="code")
                act = got.get(f.name)
                if act is None or act[0] != exp_lines or act[1] != exp_e:
                    mismatches += 1
                    if len(examples) < 5:
                        examples.append({"config": {k: v for k, v in full.items() if csm.options[k]["default_value"] != v},
                                         "input": f.read_bytes().decode("latin-1"),
                                         "expected": [exp_lines, exp_e], "actual": act})
    res = {"configurations": len(configs), "inputs_per_configuration": a.inputs, "comparisons": total,
           "mismatches": mismatches, "examples": examples}
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    (out / "model_validation.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "examples"}))
    for ex in examples:
        print(json.dumps(ex, indent=1)[:1500])
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
