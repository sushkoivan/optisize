# -*- coding: utf-8 -*-
"""Helpers for case scripts that run INSIDE Abaqus/CAE (noGUI).

Python 2.7 (Abaqus <= 2023) and 3.x (Abaqus >= 2024) compatible: no f-strings, no type hints.
Units are whatever the case uses consistently; the examples use mm, N, MPa, tonne.

Typical case script:

    import sys, json
    sys.path.insert(0, json.load(open(sys.argv[-2]))["kernel_dir"])
    import abq_kernel as K

    def main(inp):
        P = inp["params"]
        ...build or K.import_step(...), mesh, loads...
        odb = K.run_job(model_name, inp["job"], inp["cpus"])
        peak = K.max_mises(odb)
        return {"responses": {"peak_mises": peak["value"]}, "files": {"odb": odb}}

    K.run_case(main)
"""
import json
import os
import sys
import time
import traceback


def _total(seq):
    """plain loop sum: Abaqus/CAE replaces the built-in sum() with one that refuses generators"""
    t = 0.0
    for x in seq:
        t += x
    return t

from abaqus import mdb, session
from caeModules import *  # noqa: F401,F403  (loads part, mesh, ... : registers mdb.openStep and friends)
from abaqusConstants import (OFF, ON, THREE_D, DEFORMABLE_BODY, CONTOURS_ON_DEF, UNIFORM, FEATURE,
                             INTEGRATION_POINT, NODAL, INVARIANT, CONTINUOUS, PNG, FIXED)
import abaqusConstants as _C
UNIFORM_STYLE = _C.UNIFORM          # contour style constant (same name as the deformation-scaling one)


# ---------------------------------------------------------------- input / output
def read_io():
    """(input dict, result path): the runner calls  abaqus cae noGUI=case.py -- input.json result.json"""
    inp_path, res_path = sys.argv[-2], sys.argv[-1]
    with open(inp_path) as f:
        return json.load(f), os.path.abspath(res_path)


def run_case(main):
    """Call main(inp) and write its dict to result.json. Any exception lands in result.json as "error",
    so the Python side gets a readable message instead of a silent CAE crash."""
    inp, res = read_io()
    t0 = time.time()
    try:
        out = main(inp)
        out.setdefault("info", {})["abaqus_s"] = round(time.time() - t0, 1)
    except Exception:
        out = {"error": traceback.format_exc()[-2000:]}
    try:
        txt = json.dumps(out, indent=1, default=_plain)
    except Exception:
        txt = json.dumps({"error": "result not serialisable: " + traceback.format_exc()[-1500:]})
    with open(res, "w") as f:          # written in one go: never a half file
        f.write(txt)


def _plain(o):
    """Abaqus returns its own float / int types; json needs plain ones."""
    try:
        return float(o)
    except Exception:
        return str(o)


# ---------------------------------------------------------------- geometry
def import_step(model, step_file, name="PART"):
    """STEP from the CAD backend -> solid part. Units are taken as written in the file (no scaling)."""
    geo = mdb.openStep(fileName=str(step_file), scaleFromFile=OFF)
    p = model.PartFromGeometryFile(name=str(name), geometryFile=geo, combine=True,
                                   dimensionality=THREE_D, type=DEFORMABLE_BODY)
    if len(p.cells) == 0:
        raise RuntimeError("STEP import gave no solid cell: " + step_file)
    return p


def node_bbox(p):
    xs = [n.coordinates for n in p.nodes]
    lo = [min(c[i] for c in xs) for i in range(3)]
    hi = [max(c[i] for c in xs) for i in range(3)]
    return [lo, hi]


def check_bbox(p, expected, tol=0.05):
    """Closed-loop sanity check: the meshed part must have the size the parameters asked for.
    Catches unit mistakes (cm vs mm), a CAD template that did not update, or a wrong parameter name."""
    got = node_bbox(p)
    bad = []
    for k in range(2):
        for i in range(3):
            if expected[k][i] is not None and abs(got[k][i] - expected[k][i]) > tol:
                bad.append("%s%s expected %.3f got %.3f" % ("min" if k == 0 else "max", "xyz"[i], expected[k][i], got[k][i]))
    if bad:
        raise RuntimeError("geometry does not match the parameters: " + "; ".join(bad))
    return got


# ---------------------------------------------------------------- solve
def run_job(model_name, job, cpus=4):
    """Write the input deck, run Abaqus/Standard, wait, check it finished. Returns the odb path."""
    for ext in (".lck",):
        if os.path.exists(job + ext):
            os.remove(job + ext)
    job, model_name = str(job), str(model_name)
    j = mdb.Job(name=job, model=model_name, numCpus=int(cpus), numDomains=int(cpus))
    j.writeInput(consistencyChecking=OFF)
    j.submit(consistencyChecking=OFF)
    j.waitForCompletion()
    sta = open(job + ".sta").read() if os.path.exists(job + ".sta") else ""
    if "COMPLETED SUCCESSFULLY" not in sta:
        msg = ""
        if os.path.exists(job + ".dat"):
            msg = "\n".join(l for l in open(job + ".dat").read().splitlines() if "***ERROR" in l)[:1500]
        raise RuntimeError("Abaqus job %s did not complete. %s" % (job, msg))
    return os.path.abspath(job + ".odb")


# ---------------------------------------------------------------- results
def _last_frame(odb, step=None):
    st = odb.steps[step] if step else odb.steps[odb.steps.keys()[-1]]
    return st.frames[-1]


def peak_stress(odb_path, quantity="mises", step=None, position="ELEMENT_NODAL"):
    """Peak of a stress quantity in the last frame and where it is.

    quantity  "mises" or a component index 0..5 (S11, S22, S33, S12, S13, S23)
    position  "ELEMENT_NODAL" (default): values extrapolated from the integration points to the element
              nodes, not averaged. At a stress concentration the integration points sit inside the
              element, below the surface where the peak is, so their maximum reads LOW (unconservative).
              "INTEGRATION_POINT": the raw values, reported for comparison.
    """
    from odbAccess import openOdb
    import numpy as np
    import abaqusConstants as C
    odb = openOdb(str(odb_path), readOnly=True)
    try:
        fr = _last_frame(odb, step)
        field = fr.fieldOutputs["S"].getSubset(position=getattr(C, position))
        best = None                      # (value, block, index); bulk numpy blocks: seconds, not hours
        for b in field.bulkDataBlocks:
            arr = np.asarray(b.mises if quantity == "mises" else np.asarray(b.data)[:, int(quantity)]).ravel()
            if arr.size == 0:
                continue
            k = int(np.argmax(arr))
            if best is None or arr[k] > best[0]:
                best = (float(arr[k]), b, k)
        bv, b, k = best
        inst = odb.rootAssembly.instances[b.instance.name]
        el_label = int(np.asarray(b.elementLabels).ravel()[k])
        if position == "ELEMENT_NODAL":
            at = inst.getNodeFromLabel(int(np.asarray(b.nodeLabels).ravel()[k])).coordinates
        else:
            pts = [inst.getNodeFromLabel(n).coordinates for n in inst.getElementFromLabel(el_label).connectivity]
            at = [_total(p[i] for p in pts) / len(pts) for i in range(3)]
        umax = 0.0
        for ub in fr.fieldOutputs["U"].bulkDataBlocks:
            u = np.asarray(ub.data)
            if u.size:
                umax = max(umax, float(np.sqrt((u ** 2).sum(axis=1)).max()))
        n_el = int(_total(len(i.elements) for i in odb.rootAssembly.instances.values()))
        return {"value": bv, "element": el_label, "at": [float(x) for x in at],
                "max_u": umax, "n_elements": n_el, "position": position}
    finally:
        odb.close()


def max_mises(odb_path, step=None):
    """Peak von Mises: element-nodal (the one to judge) and integration-point (for comparison)."""
    en = peak_stress(odb_path, "mises", step, "ELEMENT_NODAL")
    ip = peak_stress(odb_path, "mises", step, "INTEGRATION_POINT")
    en["value_ip"] = ip["value"]
    return en


def contour_png(odb_path, png, title="", view="Iso", deform_scale=1.0, vmin=None, vmax=None, average=False):
    """von Mises contour on the deformed shape, last frame, as PNG (1600 x 1067).
    average=False shows unaveraged element-nodal values, so the legend maximum equals the peak this kernel
    reports (peak_stress, ELEMENT_NODAL). Give vmin/vmax to put several pictures on one colour scale."""
    from odbAccess import openOdb
    import visualization  # noqa: F401  (registers the odb display)
    odb = session.openOdb(name=str(odb_path), readOnly=True)
    vp = session.Viewport(name="OPTISIZE", origin=(0, 0), width=300, height=200)
    vp.setValues(displayedObject=odb)
    vp.makeCurrent()
    st = odb.steps.keys()[-1]
    vp.odbDisplay.setFrame(step=st, frame=len(odb.steps[st].frames) - 1)
    vp.odbDisplay.display.setValues(plotState=(CONTOURS_ON_DEF,))
    vp.odbDisplay.commonOptions.setValues(deformationScaling=UNIFORM, uniformScaleFactor=deform_scale, visibleEdges=FEATURE)
    vp.odbDisplay.setPrimaryVariable(variableLabel="S", outputPosition=INTEGRATION_POINT, refinement=(INVARIANT, "Mises"))
    vp.odbDisplay.contourOptions.setValues(numIntervals=12, contourStyle=CONTINUOUS, showMaxLocation=OFF)
    vp.odbDisplay.basicOptions.setValues(averageElementOutput=bool(average))
    if vmax is not None:
        vp.odbDisplay.contourOptions.setValues(maxAutoCompute=OFF, maxValue=float(vmax))
    if vmin is not None:
        vp.odbDisplay.contourOptions.setValues(minAutoCompute=OFF, minValue=float(vmin))
    if vmin is not None and vmax is not None:       # round legend steps (e.g. 0, 40, ..., 320)
        span = float(vmax) - float(vmin)
        for step in (5, 10, 20, 25, 40, 50, 100, 200, 250, 500):   # no round()/abs(): CAE overrides builtins
            n = int(span // step)
            if span - n * step < 1e-6 and 6 <= n <= 12:
                # CONTINUOUS always labels 12 steps; UNIFORM bands follow numIntervals, so the legend is exact
                vp.odbDisplay.contourOptions.setValues(contourStyle=UNIFORM_STYLE, numIntervals=n)
                break
    vp.view.setValues(session.views[str(view)])
    vp.view.fitView()
    vp.viewportAnnotationOptions.setValues(triad=ON, legend=ON, title=OFF, state=OFF, annotations=ON, compass=OFF,
                                           legendNumberFormat=FIXED, legendDecimalPlaces=0, legendBox=OFF, legendMinMax=OFF,
                                           legendFont="-*-verdana-medium-r-normal-*-*-140-*-*-p-*-*-*",
                                           triadFont="-*-verdana-medium-r-normal-*-*-120-*-*-p-*-*-*")
    if title:                                   # off by default: the figure caption says what it is
        try:
            vp.plotAnnotation(annotation=mdb.Text(name="T", text=title, offset=(8, 180)))
        except Exception:
            pass
    session.printOptions.setValues(vpDecorations=OFF, reduceColors=False)
    session.pngOptions.setValues(imageSize=(1600, 1067))
    out = str(png[:-4] if png.lower().endswith(".png") else png)
    session.printToFile(fileName=out, format=PNG, canvasObjects=(vp,))
    odb.close()
    return os.path.abspath(out + ".png")
