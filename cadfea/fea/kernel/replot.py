# -*- coding: utf-8 -*-
"""Redraw a contour picture from an existing odb (runs inside Abaqus/CAE noGUI).
    abaqus cae noGUI=replot.py -- args.json
args.json: {"odb": ..., "png": ..., "view": "Front", "vmin": 0, "vmax": 320}"""
import json
import sys

A = json.load(open(sys.argv[-1]))
sys.path.insert(0, A["kernel_dir"])
import abq_kernel as K  # noqa: E402

K.contour_png(A["odb"], A["png"], view=A.get("view", "Iso"), vmin=A.get("vmin"), vmax=A.get("vmax"),
              average=A.get("average", False))
