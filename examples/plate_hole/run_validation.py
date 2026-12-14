"""Validate the FEA chain before trusting it in a loop.

1. Ktn of a plate with a central hole vs Heywood's formula, three hole sizes.
2. Mesh convergence at d/W = 1/3: hole mesh 2x coarser, as in the loop, 2x finer.

    python examples/plate_hole/run_validation.py          (needs Abaqus; ~5 min)
Writes examples/plate_hole/results/validation.json (figures: examples/make_figures.py)
"""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
from optisize.fea import AbaqusFea  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = {"W": 40.0, "H": 160.0, "t": 2.0, "s": 100.0, "E": 68900.0, "nu": 0.33}
D_OVER_W = [0.2, 1 / 3, 0.5]
MESH = [2.0, 1.0, 0.5, 0.25, 0.125]
MF_KT = 0.25          # mesh factor of the Kt comparison (from the convergence study)


def heywood(r):
    return 2.0 + (1.0 - r) ** 3


def main():
    fea = AbaqusFea(os.path.join(HERE, "abaqus_plate.py"), cpus=4)
    work = os.path.join(ROOT, "runs", "validation")
    rows, conv = [], []
    for mf in MESH:
        p = dict(BASE, d=BASE["W"] / 3)
        res = fea.evaluate(p, work, f"plate_conv_m{round(mf * 1000)}", mesh_factor=mf)
        conv.append({"mesh_factor": mf, "ktn": res.responses["ktn"], "ktn_ip": res.responses["ktn_ip"], "n_elements": res.info["n_elements"],
                     "h_hole": res.info["h_hole"]})
        print(f"mesh factor {mf:g}: Ktn {conv[-1]['ktn']:.4f}  integration points {conv[-1]['ktn_ip']:.4f}  ({conv[-1]['n_elements']} elements)", flush=True)
    for r in D_OVER_W:
        p = dict(BASE, d=r * BASE["W"])
        res = fea.evaluate(p, work, f"plate_dW{round(r * 1000):03d}_m{round(MF_KT * 1000)}", mesh_factor=MF_KT)
        rows.append({"d_over_W": r, "ktn_fea": res.responses["ktn"], "ktn_fea_ip": res.responses["ktn_ip"], "ktn_heywood": heywood(r),
                     "error": res.responses["ktn"] / heywood(r) - 1, "n_elements": res.info["n_elements"]})
        rows[-1]["mesh_factor"] = MF_KT
        print(f"d/W {r:.3f}: Ktn FEA {rows[-1]['ktn_fea']:.3f} (integration points {rows[-1]['ktn_fea_ip']:.3f})  Heywood {heywood(r):.3f}  ({rows[-1]['error']:+.1%}), {rows[-1]['n_elements']} elements", flush=True)
    out = os.path.join(HERE, "results")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "validation.json"), "w") as f:
        json.dump({"base": BASE, "kt": rows, "convergence": conv}, f, indent=1)
    print("figures: python examples/make_figures.py")


if __name__ == "__main__":
    main()
