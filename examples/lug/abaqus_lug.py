# -*- coding: utf-8 -*-
"""Abaqus/CAE case script for the pin-loaded lug (runs inside Abaqus, noGUI).

    abaqus cae noGUI=abaqus_lug.py -- input.json result.json      (optisize.fea.AbaqusFea does this)

Geometry: STEP from the CAD backend if input.json has one, else drawn here from the parameters.
Either way the meshed part is checked against the parameters (bounding box) before solving.

Model   3D solid, C3D10 (quadratic tets), linear elastic, small strain, Abaqus/Standard.
Load    pin force F as a cosine bearing pressure on the loaded half of the hole,
        p(theta) = p0 cos(theta), p0 = 2 F / (pi r t)   (integrates to F; no pin contact modelled)
BC      clamped end face y = -L (encastre).
Checks  reaction force at the clamp must equal F (load really applied), bounding box = parameters.
Mesh    global size h = mf * clamp(R / 5, 1, 3) mm, hole edges h_hole = mf * pi d / 48 (mf = mesh_factor).
Units   mm, N, MPa.
"""
import json
import math
import sys

sys.path.insert(0, json.load(open(sys.argv[-2]))["kernel_dir"])
import abq_kernel as K  # noqa: E402

from abaqus import mdb  # noqa: E402
from abaqusConstants import (THREE_D, DEFORMABLE_BODY, COUNTERCLOCKWISE, XZPLANE, TET, FREE, C3D10,  # noqa: E402
                             STANDARD, FINER, CARTESIAN, ON, FIELD, UNSET, FROM_SECTION, MIDDLE_SURFACE)
import mesh  # noqa: E402


def build_native(m, R, t, d, L):
    r = d / 2.0
    s = m.ConstrainedSketch(name="profile", sheetSize=4 * max(R, L))
    s.Line(point1=(R, 0.0), point2=(R, -L))
    s.Line(point1=(R, -L), point2=(-R, -L))
    s.Line(point1=(-R, -L), point2=(-R, 0.0))
    s.ArcByCenterEnds(center=(0.0, 0.0), point1=(R, 0.0), point2=(-R, 0.0), direction=COUNTERCLOCKWISE)
    s.CircleByCenterPerimeter(center=(0.0, 0.0), point1=(r, 0.0))
    p = m.Part(name="LUG", dimensionality=THREE_D, type=DEFORMABLE_BODY)
    p.BaseSolidExtrude(sketch=s, depth=t)
    return p


def main(inp):
    P = inp["params"]
    R, t, d, L, F = P["R"], P["t"], P["d"], P["L"], P["F"]
    r, mf, eps = d / 2.0, float(inp.get("mesh_factor", 1.0)), 1e-3
    m = mdb.Model(name="LUG")

    # -------- geometry: from CAD (STEP) or native
    src = "step" if inp.get("step_file") else "native"
    p = K.import_step(m, inp["step_file"], "LUG") if src == "step" else build_native(m, R, t, d, L)
    dp = p.DatumPlaneByPrincipalPlane(principalPlane=XZPLANE, offset=0.0)       # split at y = 0: loaded half of the hole
    p.PartitionCellByDatumPlane(datumPlane=p.datums[dp.id], cells=p.cells)

    # -------- material, section
    mat = m.Material(name="AL")
    mat.Elastic(table=((P["E"], P["nu"]),))
    m.HomogeneousSolidSection(name="SEC", material="AL", thickness=None)
    p.SectionAssignment(region=p.Set(name="ALL", cells=p.cells), sectionName="SEC",
                        offsetType=MIDDLE_SURFACE, thicknessAssignment=FROM_SECTION)

    # -------- mesh
    h = mf * min(max(R / 5.0, 1.0), 3.0)
    h_hole = mf * math.pi * d / 48.0
    p.setMeshControls(regions=p.cells, elemShape=TET, technique=FREE)
    p.setElementType(regions=(p.cells,), elemTypes=(mesh.ElemType(elemCode=C3D10, elemLibrary=STANDARD),))
    p.seedPart(size=h, deviationFactor=0.05, minSizeFactor=0.1)
    hole_edges = p.edges.getByBoundingBox(xMin=-r - eps, yMin=-r - eps, zMin=-eps, xMax=r + eps, yMax=r + eps, zMax=t + eps)
    p.seedEdgeBySize(edges=hole_edges, size=h_hole, deviationFactor=0.05, constraint=FINER)
    p.generateMesh()
    bbox = K.check_bbox(p, [[-R, -L, 0.0], [R, R, t]], tol=0.05)       # CAD and parameters agree?

    # -------- assembly, step, BC, load
    a = m.rootAssembly
    a.DatumCsysByDefault(CARTESIAN)
    inst = a.Instance(name="LUG-1", part=p, dependent=ON)
    m.StaticStep(name="LOAD", previous="Initial")
    clamp = inst.faces.getByBoundingBox(xMin=-R - eps, yMin=-L - eps, zMin=-eps, xMax=R + eps, yMax=-L + eps, zMax=t + eps)
    m.EncastreBC(name="CLAMP", createStepName="Initial", region=a.Set(name="CLAMP", faces=clamp))
    top = inst.faces.getByBoundingBox(xMin=-r - eps, yMin=-eps, zMin=-eps, xMax=r + eps, yMax=r + eps, zMax=t + eps)
    surf = a.Surface(name="HOLE_TOP", side1Faces=top)
    m.ExpressionField(name="COSB", localCsys=None, description="cos(theta) from +Y", expression="Y / %.6f" % r)
    p0 = 2.0 * F / (math.pi * r * t)
    m.Pressure(name="BEARING", createStepName="LOAD", region=surf, distributionType=FIELD, field="COSB",
               magnitude=p0, amplitude=UNSET)

    # -------- solve and extract
    job = inp["job"]
    odb = K.run_job("LUG", job, inp.get("cpus", 4))
    peak = K.max_mises(odb)
    from odbAccess import openOdb
    o = openOdb(str(odb), readOnly=True)
    fr = o.steps["LOAD"].frames[-1]
    import numpy as np
    rf_y = K._total(float(np.asarray(b.data)[:, 1].sum()) for b in fr.fieldOutputs["RF"].bulkDataBlocks if np.asarray(b.data).size)
    o.close()
    if abs(-rf_y / F - 1.0) > 0.01:
        raise RuntimeError("reaction %.1f N does not balance the pin load %.1f N" % (-rf_y, F))
    png = K.contour_png(odb, job + ".png", view="Front")
    return {
        "responses": {"peak_mises": peak["value"], "peak_mises_ip": peak["value_ip"], "max_u": peak["max_u"]},
        "files": {"odb": odb, "png": png},
        "info": {"geometry": src, "n_elements": peak["n_elements"], "peak_at": peak["at"], "h": h, "h_hole": h_hole,
                 "reaction_N": -rf_y, "bbox": bbox, "p0_MPa": p0},
    }


K.run_case(main)
