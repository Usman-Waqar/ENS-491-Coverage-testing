"""Experiment tests: the reference model must match the real library (code mode) and deviate
only where documented (spec mode)."""

import sys
from pathlib import Path

import pytest

WS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WS))
sys.path.insert(0, str(WS / "experiments"))
pytestmark = pytest.mark.skipif(not (WS.parent / "subject_system" / "ini.c").exists(), reason="subject missing")


def test_model_matches_real_library():
    import validate_model
    assert validate_model.main(["--configs", "6", "--inputs", "60", "--seed", "7"]) == 0


def test_spec_mode_deviations():
    import csm_model as cm
    import ini_model
    d = cm.load_csm(WS / "csm.json").defaults()
    long_key = b"[s]\n" + b"k" * 60 + b" = a\n  b\n"
    code, _ = ini_model.run(long_key, d, mode="code")
    spec, _ = ini_model.run(long_key, d, mode="spec")
    assert code[-1].startswith("... " + "k" * 49 + "=b") and spec[-1].startswith("... " + "k" * 60 + "=b")   # D2 / F2
    nul = b"[s]\nk=" + b"x" * 293 + b"\0\nafter=ok\n"
    assert "... after=ok;" in ini_model.run(nul, d, mode="spec")[0]                                       # D1 / F1
    assert ini_model.run(b"[s]\nk=v\n", d) == (["... [s]", "... k=v;"], 0)
