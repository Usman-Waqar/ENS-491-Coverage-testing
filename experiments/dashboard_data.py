#!/usr/bin/env python3
"""Export the experiment results as JSON data files ({rows, meta}) for the results dashboard.

Reads experiments/out/metrics.json, model_validation.json, failure_triage.json, the 3-way run
summary and experiments/new_tests/manifest.json. Writes experiments/out/dashboard/*.json.
"""

import collections
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
DST = OUT / "dashboard"
CODE = Path(__file__).read_text()
ROWS = [("1", "Existing tests", "default", "E"), ("2", "Existing + new tests", "default", "EN"),
        ("3a", "Existing tests", "ca2", "E"), ("3b", "Existing tests", "ca3", "E"),
        ("4a", "Existing + new tests", "ca2", "EN"), ("4b", "Existing + new tests", "ca3", "EN")]
SET_NAME = {"default": "Default configuration", "ca2": "2-way covering array", "ca3": "3-way covering array"}
BUGS = {"F1": "Too-long line ending in a NUL byte: the next valid line is silently dropped",
        "F2": "Continuation of a long key is reported under a shortened, different key",
        "F3": "INI_MAX_NAME=1 silently disables multi-line values"}


def write(name, rows, inputs):
    meta = [{"label": "dashboard_data.py", "value": CODE, "type": "code", "lang": "python"},
            {"label": "Input", "value": ", ".join(inputs)},
            {"label": "Generated", "value": datetime.now(timezone.utc).isoformat(timespec="seconds")}]
    (DST / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": meta}, indent=1))


def main():
    DST.mkdir(parents=True, exist_ok=True)
    m = json.loads((OUT / "metrics.json").read_text())
    S = m["sets"]
    scen = []
    for sid, suite_name, s, suite in ROWS:
        x = S[s][suite]
        scen.append({"scenario": sid, "tests": suite_name, "configuration_set": SET_NAME[s],
                     "configurations": S[s]["configurations"], "builds": S[s]["builds"],
                     "test_runs": x["test_executions"],
                     "statement_pct": x["coverage"]["statement"][2], "branch_pct": x["coverage"]["branch"][2],
                     "function_pct": x["coverage"]["function"][2],
                     "lines_covered": x["coverage"]["statement"][0], "lines_total": x["coverage"]["statement"][1],
                     "pairs_pct": x["tested_pairs"][2], "triples_pct": x["tested_triples"][2],
                     "bugs_found": len(x["issues_found"]), "bugs": ", ".join(x["issues_found"]) or "none",
                     "seconds": S[s]["seconds"]})
    write("scenarios", scen, ["experiments/out/metrics.json"])

    bugs = []
    for bid, what in BUGS.items():
        row = {"bug": bid, "what": what}
        for sid, _, s, suite in ROWS:
            f = S[s][suite]["failures"].get(bid)
            row["s" + sid] = f["configurations"] if f else 0
        bugs.append(row)
    write("bugs", bugs, ["experiments/out/metrics.json"])

    ca3 = json.loads((OUT / "ca3" / "summary.json").read_text())
    per = collections.defaultdict(collections.Counter)
    for c in ca3["configurations"]:
        for x in c["tests"]["cases"]:
            if x["driver"].startswith("new") and x["case"] != "<driver>":
                per[x["case"]][x["status"]] += 1
    manifest = sorted(json.loads((HERE / "new_tests" / "manifest.json").read_text()), key=lambda t: (t["id"], t["file"]))
    tests = [{"test": t["id"], "file": t["file"], "title": t["title"], "targets": ", ".join(t["options"]),
              "passed_ca3": per[t["file"]].get("pass", 0), "failed_ca3": per[t["file"]].get("fail", 0)}
             for t in manifest]
    write("new_tests", tests, ["experiments/new_tests/manifest.json", "experiments/out/ca3/summary.json"])

    groups = collections.OrderedDict()
    for u in m["default_unreached"]:
        need = u["settings_shared_by_configs_reaching_it"]
        needs = ", ".join(f"{k}={v}" for k, v in need.items()) if need else "special input only"
        key = (u["function"], u["in_default_build"], needs, u["reached_by"]["default_EN"],
               u["reached_by"]["ca3_E"], u["reached_by"]["ca3_EN"])
        groups.setdefault(key, []).append(u["line"])
    yn = lambda b: "yes" if b else "no"  # noqa: E731
    unreached = [{"lines": ", ".join(str(n) for n in v), "function": k[0],
                  "in_default_build": yn(k[1]), "needs": k[2], "new_tests_default": yn(k[3]),
                  "scenario3": yn(k[4]), "scenario4": yn(k[5])} for k, v in groups.items()]
    write("default_gaps", unreached, ["experiments/out/metrics.json"])

    val = json.loads((OUT / "model_validation.json").read_text())
    tri = json.loads((OUT / "failure_triage.json").read_text())
    tot = m["totals"]
    facts = [{"fact": "model_comparisons", "value": val["comparisons"]},
             {"fact": "model_configurations", "value": val["configurations"]},
             {"fact": "model_mismatches", "value": val["mismatches"]},
             {"fact": "failing_runs", "value": tri["failing_executions"]},
             {"fact": "failing_runs_explained", "value": tri["explained_by_D1_D2"]},
             {"fact": "lines_any_build", "value": tot["executable_lines_any_build"]},
             {"fact": "lines_default_build", "value": S["default"]["default_build_lines"]},
             {"fact": "branches_any_build", "value": tot["branch_outcomes_any_build"]},
             {"fact": "required_pairs", "value": tot["required_pairs"]},
             {"fact": "required_triples", "value": tot["required_triples"]},
             {"fact": "new_tests", "value": len({t["id"] for t in manifest})},
             {"fact": "new_test_inputs", "value": len(manifest)},
             {"fact": "existing_test_cases", "value": S["default"]["E"]["test_executions"]}]
    write("facts", facts, ["experiments/out/model_validation.json", "experiments/out/failure_triage.json",
                           "experiments/out/metrics.json"])
    print("wrote", sorted(p.name for p in DST.iterdir()))


if __name__ == "__main__":
    main()
