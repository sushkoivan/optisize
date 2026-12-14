"""Mesh convergence of the lug model at one design, to pick the mesh factor the loop runs with.

    python examples/lug/mesh_study.py [R t]          (needs Abaqus)
Writes examples/lug/results/mesh_study.json
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from optisize.fea import AbaqusFea  # noqa: E402
from lug import FIXED  # noqa: E402

LEVELS = [1.0, 0.7, 0.5, 0.35]      # 0.25 needs > 25 GB RAM


def main():
    R, t = (float(sys.argv[1]), float(sys.argv[2])) if len(sys.argv) > 2 else (15.0, 6.0)
    fea = AbaqusFea(os.path.join(HERE, "abaqus_lug.py"), cpus=6)
    p = dict(FIXED, R=R, t=t)
    rows = []
    for mf in LEVELS:
        r = fea.evaluate(p, os.path.join(ROOT, "runs", "lug_mesh"), f"lug_R{round(R * 100)}_t{round(t * 100)}_m{round(mf * 1000)}", mesh_factor=mf)
        rows.append({"mesh_factor": mf, "peak_mises": r.responses["peak_mises"], "peak_mises_ip": r.responses["peak_mises_ip"],
                     "n_elements": r.info["n_elements"], "h_hole": r.info["h_hole"], "wall_s": r.info["wall_s"],
                     "reaction_N": r.info["reaction_N"]})
        print(f"mesh {mf:g}: peak {rows[-1]['peak_mises']:.2f} MPa (integration points {rows[-1]['peak_mises_ip']:.2f}), "
              f"{rows[-1]['n_elements']} elements, {rows[-1]['wall_s']:.0f} s", flush=True)
    ref = rows[-1]["peak_mises"]
    for x in rows:
        x["vs_finest"] = x["peak_mises"] / ref - 1
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "mesh_study.json"), "w") as f:
        json.dump({"R": R, "t": t, "rows": rows}, f, indent=1)


if __name__ == "__main__":
    main()
