"""Redraw the first and the final design of a loop run on one colour scale (needs Abaqus/CAE).

    python examples/lug/replot_contours.py [inventor_abaqus]
Overwrites examples/lug/results/contours_<case>_linear/it<n>.png for those two designs.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
from optisize.fea import contour  # noqa: E402

case = sys.argv[1] if len(sys.argv) > 1 else "inventor_abaqus"
res = os.path.join(HERE, "results")
h = json.load(open(os.path.join(res, f"lug_{case}_linear_history.json")))
H = h["history"]
picks = [H[0], next(e for e in H if e["iter"] == h["best_iter"])]
vmax = 20 * math.ceil(max(e["fea"]["peak_mises"] for e in picks) / 20)
for e in picks:
    out = os.path.join(res, f"contours_{case}_linear", f"it{e['iter']}.png")
    odb = e["files"]["odb"].replace("<repo>", os.path.abspath(os.path.join(HERE, "..", "..")))   # saved results use <repo>
    print(contour(odb, out, view="Front", vmin=0, vmax=vmax))
print(f"scale 0 to {vmax} MPa")
