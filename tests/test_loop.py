"""Tests that run anywhere (no CAD, no solver): the loop logic against a fake FEA."""
import math
import os
import sys

import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "examples", "lug"))

from optisize import CalibratedLoop, Design, Problem, Variable, margin_of_safety  # noqa: E402
from optisize.fea import FakeFea  # noqa: E402
from lug import FIXED, LugProblem, kt_heywood, volume_mm3  # noqa: E402


def test_margin_of_safety():
    assert margin_of_safety(240, 100, 1.2) == pytest.approx(1.0)
    assert margin_of_safety(240, 200, 1.2) == pytest.approx(0.0)
    assert margin_of_safety(240, 0, 1.5) == math.inf


def test_design_key_is_stable_and_order_free():
    a = Design({"R": 12.0, "t": 4.0})
    b = Design({"t": 4.0000000001, "R": 12.0})
    assert a.key() == b.key()
    assert a.key() != Design({"R": 12.1, "t": 4.0}).key()


def test_variable_bounds_checked():
    with pytest.raises(ValueError):
        Variable("x", 0, 1, 2)


def test_lug_hand_calc():
    p = dict(FIXED, R=20.0, t=8.0)
    assert volume_mm3(p) == pytest.approx(8 * (2 * 20 * 40 + math.pi * 400 / 2 - math.pi * 25), rel=1e-12)
    assert kt_heywood(0.0) == 3.0 and kt_heywood(1.0) == 2.0
    s = LugProblem().screen(p)["peak_mises"]
    assert s == pytest.approx(kt_heywood(0.25) * 5000 / (30 * 8))


class Bar(Problem):
    """Tension bar of width b, thickness t: stress = F / (b t). The fake FEA adds an unknown Kt."""
    variables = [Variable("t", 1, 20, 10)]
    fixed = {"b": 20.0, "F": 10000.0}

    def objective(self, p):
        return p["b"] * p["t"]

    def screen(self, p):
        return {"s": p["F"] / (p["b"] * p["t"])}

    def margins(self, r, p):
        return {"yield": margin_of_safety(250.0, r["s"], 1.25)}


@pytest.mark.parametrize("kt", [0.8, 1.0, 1.7, 3.0])
def test_loop_finds_true_optimum_with_constant_kt(kt, tmp_path):
    fea = FakeFea(lambda p, mf: {"s": kt * p["F"] / (p["b"] * p["t"])})
    res = CalibratedLoop(Bar(), fea=fea, workdir=str(tmp_path), mesh_check=False, verbose=False).run()
    t_exact = kt * 10000 * 1.25 / (20 * 250)               # MS = 0 exactly
    assert res.converged
    assert res.final["ms_fea_min"] >= 0
    assert res.design["t"] == pytest.approx(t_exact, rel=0.04)
    assert fea.calls <= 3                                    # constant Kt: one correction is enough


def test_loop_on_lug_with_geometry_dependent_kt(tmp_path):
    def fea_fn(p, mf):
        hand = LugProblem().screen(p)["peak_mises"]
        return {"peak_mises": hand * (1.6 + 0.8 * p["d"] / (2 * p["R"]))}
    fea = FakeFea(fea_fn)
    loop = CalibratedLoop(LugProblem(), fea=fea, workdir=str(tmp_path), mesh_check=True, verbose=False)
    res = loop.run()
    assert res.converged
    assert 0.0 <= res.final["ms_fea_min"] <= loop.ms_band
    assert res.design["R"] / FIXED["d"] >= 1.2 - 1e-6
    assert len(res.history) <= 6
    assert res.mesh_check["change"]["peak_mises"] == pytest.approx(0.0)


def test_unreachable_design_raises(tmp_path):
    class Impossible(Bar):
        variables = [Variable("t", 1, 2, 1.5)]
    fea = FakeFea(lambda p, mf: {"s": 1.0})
    with pytest.raises(RuntimeError):
        CalibratedLoop(Impossible(), fea=fea, workdir=str(tmp_path), verbose=False).run()


def _true_optimum(fea_fn):
    """Optimum of the (fake) FEA model itself, by brute force: what the loop should find."""
    pr = LugProblem()
    best = None
    for R in np.linspace(12.0, 30.0, 721):
        p = dict(FIXED, R=R, t=1.0)
        s1 = fea_fn(p, 1.0)["peak_mises"]                # stress ~ 1/t at fixed R
        t = s1 * 1.25 / 241.0                             # MS = 0
        if 2.0 <= t <= 20.0:
            m = pr.objective(dict(FIXED, R=R, t=t))
            if best is None or m < best[0]:
                best = (m, R, t)
    return best


def _fea_kt_of_R(p, mf):
    # a pin-loaded hole concentrates much more in a narrow lug: c grows as R shrinks
    hand = LugProblem().screen(p)["peak_mises"]
    return {"peak_mises": hand * (1.2 + 6.0 * (p["d"] / (2 * p["R"])) ** 2)}


def test_linear_correction_finds_fea_optimum(tmp_path):
    m_true, R_true, t_true = _true_optimum(_fea_kt_of_R)
    lin = CalibratedLoop(LugProblem(), fea=FakeFea(_fea_kt_of_R), workdir=str(tmp_path), correction="linear",
                         mesh_check=False, verbose=False).run()
    assert lin.converged
    assert 0.0 <= lin.final["ms_fea_min"] <= 0.03
    # the mass is flat along the constraint near the optimum, so judge the mass, and R only loosely
    assert lin.final["objective"] == pytest.approx(m_true, rel=0.015)
    assert lin.design["R"] == pytest.approx(R_true, abs=2.5)


def test_scalar_correction_is_feasible_but_may_miss_optimum(tmp_path):
    m_true, R_true, _ = _true_optimum(_fea_kt_of_R)
    sc = CalibratedLoop(LugProblem(), fea=FakeFea(_fea_kt_of_R), workdir=str(tmp_path), correction="scalar",
                        mesh_check=False, verbose=False).run()
    assert sc.converged and 0.0 <= sc.final["ms_fea_min"] <= 0.03     # always a verified, feasible design
    assert sc.final["objective"] >= m_true * 0.999                   # never better than the true optimum
    lin = CalibratedLoop(LugProblem(), fea=FakeFea(_fea_kt_of_R), workdir=str(tmp_path), correction="linear",
                         mesh_check=False, verbose=False).run()
    assert lin.final["objective"] < sc.final["objective"]            # here c depends on R: linear wins
