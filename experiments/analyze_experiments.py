#!/usr/bin/env python3
"""Compute the metrics of the four scenarios from the experiment runs.

For every configuration set (default, ca2, ca3) and suite (E = existing, EN = existing + new):

  cost        configurations, separate builds, test executions
  code        statement / branch / function coverage of ini.c, unioned over the configurations.
              Denominator = every line / branch outcome / function that exists in AT LEAST ONE
              build (compile-time options remove code), so all scenarios are measured against the
              same total. The default build alone contains fewer lines.
  settings    tested t-way interaction coverage (t = 2, 3): the share of all valid pairs / triples
              of option values that were actually exercised by a test run. A test run exercises the
              compile-time settings of its build plus the runtime settings it really used (the
              developer drivers hard-wire theirs; the new tests use the configuration's).
  failures    failing test executions, grouped into distinct issues (F1, F2, F3, other)
  unreached   code the existing suite never runs in the default configuration, with the settings
              that the 3-way run needed to reach it

Writes experiments/out/metrics.json.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
WS = HERE.parent
sys.path.insert(0, str(WS))
sys.path.insert(0, str(HERE))

import acts_bridge as ab  # noqa: E402
import analyze_coverage as ac  # noqa: E402
import csm_model as cm  # noqa: E402

OUT = HERE / "out"
SETS = ["default", "ca2", "ca3"]
DEV_RUNTIME = {"unittest": {"api_entry_point": "ini_parse", "handler_return_policy": "reject_flagged"},
               "unittest_string": {"api_entry_point": "ini_parse_string", "handler_return_policy": "accept_all"},
               "unittest_alloc": {"api_entry_point": "ini_parse_string", "handler_return_policy": "accept_all"},
               "unittest_file_error": {"api_entry_point": "ini_parse_file", "handler_return_policy": "accept_all"}}


def run_dir(name: str) -> Path:
    return sorted((OUT / name / "runs").iterdir())[-1]


def classify(case: dict, cfg: dict) -> str:
    """Map a failing new-test execution to an issue id, by what the difference looks like.

    F1  n04 (NUL byte at the end of an overlong line): a following line is missing.
    F3  multi-line values on with INI_MAX_NAME=1: continuation lines are not recognised at all.
    F2  a continuation is reported under a SHORTER name than the line it continues.
    other  anything else (would need manual triage)."""
    f = case["case"]
    if f.startswith("n04"):
        return "F1"
    if cfg.get("INI_MAX_NAME") == 1 and cfg.get("INI_ALLOW_MULTILINE") == 1:
        return "F3"
    diff = case.get("diff", [])
    exp_names = [d[5:].split("=")[0] for d in diff if d.startswith("-... ")]
    act_names = [d[5:].split("=")[0] for d in diff if d.startswith("+... ")]
    if any(a != e and e.startswith(a) for e in exp_names for a in act_names):
        return "F2"
    return "other"


def main() -> int:
    csm = cm.load_csm(WS / "csm.json")
    gms = {t: ab.gm_from_meta(json.loads((OUT / "ca" / f"inih_t{t}.acts.map.json").read_text())) for t in (2, 3)}
    required = {t: gms[t].required_tuples()[0]["R1"] for t in (2, 3)}
    rel = {t: gms[t].relations[0] for t in (2, 3)}
    timings = json.loads((OUT / "timings.json").read_text()) if (OUT / "timings.json").exists() else {}
    t_default = json.loads((OUT / "timings_default.json").read_text()) if (OUT / "timings_default.json").exists() else {}
    timings = {**t_default, **timings}

    runs = {n: run_dir(n) for n in SETS}
    summaries = {n: json.loads((runs[n] / "summary.json").read_text()) for n in SETS}
    indexes = {n: json.loads((runs[n] / "coverage_index.json").read_text()) for n in SETS}
    all_lines, all_br = set(), set()
    for idx in indexes.values():
        all_lines |= set(idx["executable_lines"])
        all_br |= set(idx["branches"])
    fns = ac._functions(runs["ca3"], next(iter(indexes["ca3"]["configs"])))
    fn_lines = [(f"{{subject}}/{name}", a, b, fn) for name, a, b, fn in fns]

    def code_cov(idx, key):
        L, B = set(), set()
        for c in idx[key].values():
            L |= ac._expand(c["lines"])
            B |= set(c["branches_taken"])
        fh = sum(1 for f, a, b, _ in fn_lines if any(f"{f}:{x}" in L for x in range(a, b + 1)))
        pc = lambda x, y: round(100 * x / y, 2)  # noqa: E731
        return {"statement": [len(L & all_lines), len(all_lines), pc(len(L & all_lines), len(all_lines))],
                "branch": [len(B & all_br), len(all_br), pc(len(B & all_br), len(all_br))],
                "function": [fh, len(fn_lines), pc(fh, len(fn_lines))], "_lines": L, "_branches": B}

    res = {"totals": {"executable_lines_any_build": len(all_lines), "branch_outcomes_any_build": len(all_br),
                      "functions": len(fn_lines), "required_pairs": len(required[2]),
                      "required_triples": len(required[3])},
           "sets": {}}
    for n in SETS:
        s, idx = summaries[n], indexes[n]
        cfgs = {c["config_id"]: c for c in s["configurations"]}
        out = {"configurations": len(cfgs), "builds": s["aggregate"]["builds"], "seconds": timings.get(n),
               "default_build_lines": None}
        for suite in ("E", "EN"):
            dev_only = suite == "E"
            cov = code_cov(idx, "configs_developer" if dev_only else "configs")
            tuples = {2: set(), 3: set()}
            execs = Counter()
            fails, fail_execs = defaultdict(set), Counter()
            oracle = Counter()
            for cid, c in cfgs.items():
                if not c.get("tests"):
                    continue
                full = c["configuration"]
                ran = {}
                for case in c["tests"]["cases"]:
                    d = case["driver"]
                    is_dev = d in DEV_RUNTIME
                    if dev_only and not is_dev:
                        continue
                    if case["status"] in ("skipped", "build_failed"):
                        continue
                    execs["dev" if is_dev else "new"] += 1
                    ran[d] = True
                    oracle["with_oracle" if case["oracles"] else "no_oracle"] += 1
                    if case["status"] in ("fail", "crash"):
                        issue = "crash" if case["status"] == "crash" else (
                            "developer-baseline" if is_dev else classify(case, full))
                        fails[issue].add(cid)
                        fail_execs[issue] += 1
                for d in ran:
                    eff = dict(full)
                    eff.update(DEV_RUNTIME.get(d, {}))
                    norm = gms[2].normalise(eff)
                    for t in (2, 3):
                        tuples[t] |= gms[t].tuples_of(norm, rel[t]) & required[t]
            out[suite] = {
                "coverage": {k: v for k, v in cov.items() if not k.startswith("_")},
                "tested_pairs": [len(tuples[2]), len(required[2]), round(100 * len(tuples[2]) / len(required[2]), 2)],
                "tested_triples": [len(tuples[3]), len(required[3]), round(100 * len(tuples[3]) / len(required[3]), 2)],
                "test_executions": sum(execs.values()), "executions_by_suite": dict(execs),
                "oracle": dict(oracle),
                "failures": {k: {"executions": fail_execs[k], "configurations": len(v), "config_ids": sorted(v)[:12]}
                             for k, v in sorted(fails.items())},
                "issues_found": sorted(k for k in fails if k in ("F1", "F2", "F3")),
                "other_failures": sorted(k for k in fails if k not in ("F1", "F2", "F3")),
            }
            out[suite]["_lines"] = cov["_lines"]
        res["sets"][n] = out
    default_cfg = summaries["default"]["configurations"][0]
    res["sets"]["default"]["default_build_lines"] = default_cfg["coverage"]["developer_suite"]["statement"]["total"]
    res["sets"]["default"]["default_build_branches"] = default_cfg["coverage"]["developer_suite"]["branch"]["total"]

    # code the existing suite cannot reach in the default configuration, and what reaches it
    gm = gms[2]
    attr = ac.attribution(gm, indexes["ca3"], (WS / csm.data["system"]["local_path"]).resolve(), fns)
    by_key = {e["key"]: e for e in attr["lines"]}
    unreached = []
    e_def = res["sets"]["default"]["E"]["_lines"]
    en_def = res["sets"]["default"]["EN"]["_lines"]
    en_ca3 = res["sets"]["ca3"]["EN"]["_lines"]
    e_ca3 = res["sets"]["ca3"]["E"]["_lines"]
    default_compiled = set(ac._expand(indexes["default"]["configs"]["default-001"]["lines_compiled"]))
    for k in sorted(all_lines - e_def, key=lambda x: int(x.split(":")[1])):
        e = by_key.get(k, {})
        unreached.append({"line": int(k.split(":")[1]), "function": ac._fn_of(fns, k), "source": ac._source_line(
            (WS / csm.data["system"]["local_path"]).resolve(), k),
            "in_default_build": k in default_compiled,
            "reached_by": {"default_EN": k in en_def, "ca3_E": k in e_ca3, "ca3_EN": k in en_ca3},
            "settings_shared_by_configs_reaching_it": e.get("shared_settings")})
    res["default_unreached"] = unreached
    for n in SETS:
        for suite in ("E", "EN"):
            res["sets"][n][suite].pop("_lines", None)
    (OUT / "metrics.json").write_text(json.dumps(res, indent=1, default=list))
    print(json.dumps({n: {s: {"stmt": res["sets"][n][s]["coverage"]["statement"][2],
                              "branch": res["sets"][n][s]["coverage"]["branch"][2],
                              "pairs": res["sets"][n][s]["tested_pairs"][2],
                              "triples": res["sets"][n][s]["tested_triples"][2],
                              "issues": res["sets"][n][s]["issues_found"], "other": res["sets"][n][s]["other_failures"]}
                          for s in ("E", "EN")} for n in SETS}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
