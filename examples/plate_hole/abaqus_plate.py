# -*- coding: utf-8 -*-
"""Validation case (runs inside Abaqus/CAE, noGUI): finite-width plate with a central hole in tension.

Quarter model x in [0, W/2], y in [0, H/2], half thickness z in [0, t/2] with symmetry on x = 0, y = 0,
z = 0. Gross stress s on the end y = H/2. Response: peak S22 (hoop stress at the hole edge) and the
net-section concentration factor Ktn = S22_max / (s W / (W - d)).
Same element type and the same hole seeding rule as the lug (48 elements round the full hole at
mesh_factor 1), so this case tells how far that mesh is from converged.
"""
import json
import math
import sys

sys.path.insert(0, json.load(open(sys.argv[-2]))["kernel_dir"])
import abq_kernel as K  # noqa: E402

from abaqus import mdb  # noqa: E402
from abaqusConstants import (THREE_D, DEFORMABLE_BODY, CLOCKWISE, TET, FREE, C3D10, STANDARD, FINER,  # noqa: E402
                             CARTESIAN, ON, UNSET, FROM_SECTION, MIDDLE_SURFACE, UNIFORM)
import mesh  # noqa: E402


def main(inp):
    P = inp["params"]
    W, H, t, d, s = P["W"], P["H"], P["t"], P["d"], P["s"]
    r, mf, eps = d / 2.0, float(inp.get("mesh_factor", 1.0)), 1e-3
    m = mdb.Model(name="PLATE")
    sk = m.ConstrainedSketch(name="q", sheetSize=4 * H)
    sk.Line(point1=(r, 0.0), point2=(W / 2, 0.0))
    sk.Line(point1=(W / 2, 0.0), point2=(W / 2, H / 2))
    sk.Line(point1=(W / 2, H / 2), point2=(0.0, H / 2))
    sk.Line(point1=(0.0, H / 2), point2=(0.0, r))
    sk.ArcByCenterEnds(center=(0.0, 0.0), point1=(0.0, r), point2=(r, 0.0), direction=CLOCKWISE)
    p = m.Part(name="PLATE", dimensionality=THREE_D, type=DEFORMABLE_BODY)
    p.BaseSolidExtrude(sketch=sk, depth=t / 2)
    mat = m.Material(name="MAT")
    mat.Elastic(table=((P["E"], P["nu"]),))
    m.HomogeneousSolidSection(name="SEC", material="MAT", thickness=None)
    p.SectionAssignment(region=p.Set(name="ALL", cells=p.cells), sectionName="SEC",
                        offsetType=MIDDLE_SURFACE, thicknessAssignment=FROM_SECTION)
    h = mf * min(max(W / 10.0, 1.0), 3.0)
    h_hole = mf * math.pi * d / 48.0
    p.setMeshControls(regions=p.cells, elemShape=TET, technique=FREE)
    p.setElementType(regions=(p.cells,), elemTypes=(mesh.ElemType(elemCode=C3D10, elemLibrary=STANDARD),))
    p.seedPart(size=h, deviationFactor=0.05, minSizeFactor=0.1)
    hole_edges = p.edges.getByBoundingBox(xMin=-eps, yMin=-eps, zMin=-eps, xMax=r + eps, yMax=r + eps, zMax=t / 2 + eps)
    p.seedEdgeBySize(edges=hole_edges, size=h_hole, deviationFactor=0.05, constraint=FINER)
    p.generateMesh()
    K.check_bbox(p, [[0.0, 0.0, 0.0], [W / 2, H / 2, t / 2]])

    a = m.rootAssembly
    a.DatumCsysByDefault(CARTESIAN)
    i = a.Instance(name="P-1", part=p, dependent=ON)
    m.StaticStep(name="LOAD", previous="Initial")
    big = 10 * H
    fx = i.faces.getByBoundingBox(xMin=-eps, yMin=-eps, zMin=-eps, xMax=eps, yMax=big, zMax=big)
    fy = i.faces.getByBoundingBox(xMin=-eps, yMin=-eps, zMin=-eps, xMax=big, yMax=eps, zMax=big)
    fz = i.faces.getByBoundingBox(xMin=-eps, yMin=-eps, zMin=-eps, xMax=big, yMax=big, zMax=eps)
    m.XsymmBC(name="SX", createStepName="Initial", region=a.Set(name="SX", faces=fx))
    m.YsymmBC(name="SY", createStepName="Initial", region=a.Set(name="SY", faces=fy))
    m.ZsymmBC(name="SZ", createStepName="Initial", region=a.Set(name="SZ", faces=fz))
    top = i.faces.getByBoundingBox(xMin=-eps, yMin=H / 2 - eps, zMin=-eps, xMax=big, yMax=H / 2 + eps, zMax=big)
    m.Pressure(name="TENSION", createStepName="LOAD", region=a.Surface(name="TOP", side1Faces=top),
               distributionType=UNIFORM, magnitude=-s, amplitude=UNSET)          # negative pressure = tension

    odb = K.run_job("PLATE", inp["job"], inp.get("cpus", 4))
    en = K.peak_stress(odb, 1, position="ELEMENT_NODAL")          # S22 = hoop stress at the hole edge
    ip = K.peak_stress(odb, 1, position="INTEGRATION_POINT")
    s_net = s * W / (W - d)
    return {"responses": {"s22_max": en["value"], "ktn": en["value"] / s_net, "ktn_ip": ip["value"] / s_net},
            "files": {"odb": odb},
            "info": {"n_elements": en["n_elements"], "h": h, "h_hole": h_hole, "s_net": s_net, "peak_at": en["at"]}}


K.run_case(main)
