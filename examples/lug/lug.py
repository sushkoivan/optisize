r"""Pin-loaded lug: problem definition and hand calc.

Geometry (mm), hole centre at the origin, lug in the XY plane, thickness along +Z:

          ___
        /     \        head: half circle of radius R around the hole
       |   O   |       hole: diameter d, the pin pulls the lug in +Y with force F
       |       |
       |       |       shank: width 2R, from y = 0 down to y = -L, clamped at y = -L
       |_______|

Design variables: R (head radius = half width) and t (thickness).
Minimise mass so the peak von Mises stress stays under yield / FoS.

The hand calc on purpose is a SIMPLE first guess: net-section stress x Heywood's open-hole
concentration factor  Ktn = 2 + (1 - d/W)^3 . A pin-loaded hole concentrates more than an open
hole, and the loop is meant to find that out from the FEA and correct the screen. That is the point
of the demo: start from a textbook estimate, let the FEA set the level.

Not a lug design method. For real lugs use ESDU 91008 / Melcon & Hoblit / Bruhn D1 (net tension,
shear-out, bearing) and test.
"""
import math
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from optisize import Problem, Variable, margin_of_safety  # noqa: E402

# ---------------------------------------------------------------- inputs (mm, N, MPa, t/mm^3)
FIXED = {
    "d": 10.0,            # hole / pin diameter
    "L": 40.0,            # shank length, hole centre to clamped end
    "F": 5000.0,          # limit pin load, N
    "E": 68900.0,         # 6061-T6 Young's modulus, MPa
    "nu": 0.33,
    "rho": 2.70e-9,       # t/mm^3
}
FTY = 241.0               # 6061-T6 yield, MPa (35 ksi, MMPDS minimum for plate; check your own source)
FOS = 1.25                # factor of safety on yield at limit load (demo value)
ED_MIN = 1.2              # minimum edge distance R/d (keeps the head from becoming a thin ring)


def volume_mm3(p):
    R, t, d, L = p["R"], p["t"], p["d"], p["L"]
    return t * (2 * R * L + math.pi * R ** 2 / 2 - math.pi * d ** 2 / 4)


def kt_heywood(d_over_w):
    """Net-section concentration factor, finite-width plate with an open central hole in tension
    (Heywood; quoted in Pilkey & Pilkey, Peterson's Stress Concentration Factors, 3rd ed., ch. 4)."""
    return 2.0 + (1.0 - d_over_w) ** 3


class LugProblem(Problem):
    variables = [
        Variable("R", 8.0, 30.0, 20.0, "mm"),
        Variable("t", 2.0, 20.0, 8.0, "mm"),
    ]
    fixed = FIXED

    def objective(self, p):
        return volume_mm3(p) * p["rho"] * 1e6          # mass in g

    def screen(self, p):
        W = 2 * p["R"]
        s_net = p["F"] / ((W - p["d"]) * p["t"])
        return {"peak_mises": kt_heywood(p["d"] / W) * s_net}

    def margins(self, r, p):
        return {"yield": margin_of_safety(FTY, r["peak_mises"], FOS)}

    def constraints(self, p):
        return {"edge_distance": p["R"] / p["d"] - ED_MIN}


def expected_bbox(p):
    return [[-p["R"], -p["L"], 0.0], [p["R"], p["R"], p["t"]]]


if __name__ == "__main__":
    pr = LugProblem()
    p = dict(FIXED, R=20.0, t=8.0)
    print("start design:", {k: p[k] for k in ("R", "t")}, f"mass {pr.objective(p):.1f} g",
          f"peak (hand) {pr.screen(p)['peak_mises']:.1f} MPa", f"MS {pr.margins(pr.screen(p), p)['yield']:+.3f}")
