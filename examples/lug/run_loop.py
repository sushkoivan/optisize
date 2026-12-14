"""Size the pin-loaded lug with the closed loop: hand calc -> Inventor -> Abaqus -> corrected hand calc.

    python examples/lug/run_loop.py                       # Inventor + Abaqus, first-order (linear) correction
    python examples/lug/run_loop.py --correction scalar   # cheaper: one FEA per iteration, only rescales
    python examples/lug/run_loop.py --cad none            # Abaqus draws the geometry itself
    python examples/lug/run_loop.py --fea fake            # no solver: a made-up FEA, to try the loop

Results: examples/lug/results/ (history JSON/CSV, summary, contour pictures).
Figures for the README: python examples/make_figures.py
"""
import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from optisize import CalibratedLoop  # noqa: E402
from optisize import report  # noqa: E402
from optisize.cad import NoCad  # noqa: E402
from optisize.fea import AbaqusFea, FakeFea  # noqa: E402
from lug import FOS, FTY, LugProblem, volume_mm3  # noqa: E402


def fake_fea(p, mesh_factor):
    """Pretend FEA: the pin-loaded hole concentrates more than the open-hole hand calc, and more so
    for narrow lugs. Only for trying the loop without Abaqus; the numbers mean nothing."""
    hand = LugProblem().screen(p)["peak_mises"]
    return {"peak_mises": hand * (1.6 + 0.8 * p["d"] / (2 * p["R"])) * (1 + 0.01 * mesh_factor)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cad", choices=["inventor", "none"], default="inventor")
    ap.add_argument("--fea", choices=["abaqus", "fake"], default="abaqus")
    ap.add_argument("--correction", choices=["linear", "scalar"], default="linear")
    ap.add_argument("--cpus", type=int, default=4)
    ap.add_argument("--mesh", type=float, default=0.7, help="mesh factor of the loop runs (smaller = finer); 0.7 from mesh_study.py")
    ap.add_argument("--work", default=os.path.join(ROOT, "runs", "lug"))
    a = ap.parse_args()

    if a.cad == "inventor":
        from optisize.cad import InventorCad
        tpl = os.path.join(HERE, "cad", "lug_template.ipt")
        if not os.path.exists(tpl):
            sys.exit("no template: run  python examples/lug/make_inventor_template.py  first")
        cad = InventorCad(tpl)
    else:
        cad = NoCad()
    fea = AbaqusFea(os.path.join(HERE, "abaqus_lug.py"), cpus=a.cpus) if a.fea == "abaqus" else FakeFea(fake_fea)

    loop = CalibratedLoop(LugProblem(), fea=fea, cad=cad, workdir=os.path.join(a.work, a.correction), mesh=a.mesh,
                          correction=a.correction)
    res = loop.run()

    out = os.path.join(HERE, "results")
    tag = f"{a.cad}_{a.fea}_{a.correction}"
    files = report.save(res, out, f"lug_{tag}")
    cont = os.path.join(out, f"contours_{tag}")
    os.makedirs(cont, exist_ok=True)
    for h in res.history:                 # keep the Abaqus contour picture of every iteration
        png = h["files"].get("png")
        if png and os.path.exists(png):
            shutil.copyfile(png, os.path.join(cont, f"it{h['iter']}.png"))
    if res.mesh_check and res.mesh_check["files"].get("png"):
        shutil.copyfile(res.mesh_check["files"]["png"], os.path.join(cont, "final_fine.png"))
    report.plot(res, os.path.join(out, f"lug_{tag}_convergence.png"), objective_label="Lug mass, $m$ (g)",
                ms_band=(loop.ms_target, loop.ms_target + loop.ms_band))

    f = res.final
    p = dict(LugProblem.fixed, **res.design)
    summary = {
        "backends": tag, "converged": res.converged, "reason": res.reason, "iterations": len(res.history),
        "cad_fea_runs": res.n_fea, "best_iter": res.best_iter,
        "design": {k: round(v, 3) for k, v in res.design.items()},
        "mass_g": round(f["objective"], 2),
        "volume_hand_mm3": round(volume_mm3(p), 1),
        "volume_cad_mm3": round(f["cad_volume_mm3"], 1) if f["cad_volume_mm3"] else None,
        "peak_mises_fea_MPa": round(f["fea"]["peak_mises"], 2),
        "peak_mises_hand_calc_MPa": round(f["screen"]["peak_mises"], 2),
        "correction_factor": round(f["c_new"]["peak_mises"], 4),
        "ms_yield_fea": round(f["ms_fea"]["yield"], 4),
        "allowable": f"Fty {FTY} MPa, FoS {FOS}",
        "mesh_check": None if not res.mesh_check else {
            "ok": res.mesh_check["ok"], "mesh_factor_loop": a.mesh, "mesh_factor_check": res.mesh_check["mesh_factor"],
            "n_elements_loop": f["info"].get("n_elements"),
            "peak_change": round(res.mesh_check["change"]["peak_mises"], 4),
            "ms_yield_fine": round(res.mesh_check["ms_fine"]["yield"], 4),
            "n_elements_fine": res.mesh_check["info"].get("n_elements")},
        "files": files,
    }
    with open(os.path.join(out, f"lug_summary_{tag}.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != "files"}, indent=1))


if __name__ == "__main__":
    main()
