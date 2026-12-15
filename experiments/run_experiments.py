#!/usr/bin/env python3
"""Run the four test scenarios requested by the supervisor.

  Scenario 1  existing test suite (E)                 on the default configuration
  Scenario 2  existing + new test cases (E+N)          on the default configuration
  Scenario 3  existing test suite (E)                 on the 2-way and 3-way covering arrays
  Scenario 4  existing + new test cases (E+N)          on the 2-way and 3-way covering arrays

Each configuration set (default, CA2, CA3) is built and run ONCE with both suites:
build_and_test.py runs the existing developer tests first, takes a coverage snapshot
("developer_suite" = E), then runs the new tests and takes a second snapshot ("all_tests" = E+N).
So scenario 1 and 2 come from the same run, as do 3 and 4; nothing differs except which tests
are counted.

  E  = inih's own tests, unchanged: tests/unittest.c (13 files), unittest_string.c (6 strings),
       unittest_alloc.c (1), unittest_file_error.c (1) = 21 test cases. Oracle: the developers'
       golden output when one exists for the configuration; otherwise crashes and memory errors
       (AddressSanitizer / UndefinedBehaviorSanitizer).
  N  = 20 new test inputs (experiments/new_tests.py), run through drivers/csm_driver.c with the
       configuration's runtime options. Oracles: exact output predicted by the reference model
       (ini_model.py, spec mode); differential check between two parse functions; sanitizers.

  python3 experiments/run_experiments.py [--sets default ca2 ca3] [--no-sanitize]
Outputs: experiments/out/<set>/ (harness results) and experiments/out/<set>.configs.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WS = HERE.parent
sys.path.insert(0, str(WS))
sys.path.insert(0, str(HERE))

import acts_bridge as ab  # noqa: E402
import csm_model as cm  # noqa: E402
import ini_model  # noqa: E402
import validate_constraints as vc  # noqa: E402

OUT = HERE / "out"
NEW = HERE / "new_tests"


def overlay_model() -> Path:
    """csm.json with the test suite replaced by: 4 developer drivers + the new-test drivers."""
    raw = json.loads((WS / "csm.json").read_text())
    raw = json.loads(json.dumps(raw).replace("{workspace}", str(WS)))
    raw["system"]["local_path"] = str((WS / raw["system"]["local_path"]).resolve())
    manifest = json.loads((NEW / "manifest.json").read_text())
    drivers = [d for d in raw["test_suite"]["drivers"] if d["origin"] == "developer"]
    base = next(d for d in raw["test_suite"]["drivers"] if d["id"] == "csm_driver")

    def new_driver(did, files, notes, shim=None, env=None, when=None):
        d = json.loads(json.dumps(base))
        d.update(id=did, origin="generated", notes=notes, args=[str(NEW / f) for f in files])
        d.pop("baseline_proxy_for", None)
        d.pop("baseline_valid_when", None)
        if shim:
            d["extra_link_sources_when"] = [{"when": "true", "sources": [str(WS / "drivers" / shim)]}]
        if env:
            d["env"] = env
        if when:
            d["compatible_when"] = when
        return d

    drivers.append(new_driver("new_tests", [m["file"] for m in manifest if m["driver"] == "new_tests"],
                              "New test cases (suite N), oracle predicted by experiments/ini_model.py"))
    drivers.append(new_driver("new_tests_failmalloc", [m["file"] for m in manifest if m["driver"] == "new_tests_failmalloc"],
                              "Suite N, N13: every ini_malloc fails", "failalloc_shim.c",
                              {"INI_FAIL_MALLOC_FROM": "1"}, "INI_USE_STACK == 0 and INI_CUSTOM_ALLOCATOR == 1"))
    drivers.append(new_driver("new_tests_failrealloc", [m["file"] for m in manifest if m["driver"] == "new_tests_failrealloc"],
                              "Suite N, N14: every ini_realloc fails", "failalloc_shim.c",
                              {"INI_FAIL_REALLOC_FROM": "1"},
                              "INI_USE_STACK == 0 and INI_CUSTOM_ALLOCATOR == 1 and INI_ALLOW_REALLOC == 1"))
    raw["test_suite"]["drivers"] = drivers
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "csm_experiment.json"
    p.write_text(json.dumps(raw, indent=1))
    cm.load_csm(p)  # validates against the schema
    return p


def config_set(name: str, csm: cm.CSM) -> list[dict]:
    if name == "default":
        return [{}]
    t = name[-1]
    imp = OUT / "ca" / f"inih_t{t}.configs.json"
    if not imp.exists():
        meta = json.loads((OUT / "ca" / f"inih_t{t}.acts.map.json").read_text())
        res = ab.import_csv(meta, (OUT / "ca" / f"inih_t{t}.csv").read_text(), "cost-aware", "builtin",
                            {"engine": "builtin one-level greedy", "csv": f"inih_t{t}.csv"})
        if res["problems"]:
            raise SystemExit(f"covering array t={t}: {res['problems']}")
        imp.write_text(json.dumps(res, indent=1))
    return [c["configuration"] for c in json.loads(imp.read_text())["configs"]]


def expectations(full: dict, manifest: list[dict]) -> dict:
    exp = {}
    for m in manifest:
        data = (NEW / m["file"]).read_bytes()
        trace, e = ini_model.run(data, full, mode="spec",
                                 fail_malloc=m["driver"] == "new_tests_failmalloc",
                                 fail_realloc=m["driver"] == "new_tests_failrealloc")
        rec = {"driver": m["driver"], "trace": trace, "e": e}
        if m.get("contains_nul") and full["api_entry_point"] == "ini_parse_string":
            # ini_parse_string() takes a NUL-terminated string by contract: it legitimately sees
            # less input than the reference parse, so the differential check does not apply
            rec["skip_differential"] = True
        exp[m["file"]] = rec
    return exp


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sets", nargs="+", default=["default", "ca2", "ca3"])
    ap.add_argument("--no-sanitize", action="store_true")
    a = ap.parse_args(argv)
    overlay = overlay_model()
    csm = cm.load_csm(WS / "csm.json")
    manifest = json.loads((NEW / "manifest.json").read_text())
    timings = {}
    for name in a.sets:
        rows = config_set(name, csm)
        entries = []
        for i, cfg in enumerate(rows, 1):
            full, _ = vc.complete(csm, cfg)
            entries.append({"config_id": f"{name}-{i:03d}", "source": name, "configuration": cfg,
                            "expectations": expectations(full, manifest)})
        cfg_file = OUT / f"{name}.configs.json"
        cfg_file.write_text(json.dumps({"configs": entries}, indent=1))
        cmd = [sys.executable, str(WS / "build_and_test.py"), "--csm", str(overlay), "--configs", str(cfg_file),
               "--results-dir", str(OUT / name), "--no-per-case", "--quiet", "--label", f"experiment: {name}"]
        if a.no_sanitize:
            cmd.append("--no-sanitize")
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True)
        timings[name] = round(time.time() - t0, 1)
        (OUT / f"{name}.log").write_text(r.stdout + r.stderr)
        print(f"{name}: {len(rows)} configurations, exit {r.returncode}, {timings[name]} s")
    (OUT / "timings.json").write_text(json.dumps(timings, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
