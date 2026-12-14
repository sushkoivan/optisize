"""Create the parametric lug template (lug_template.ipt) in Autodesk Inventor through COM.

The part is driven by four user parameters: R, t, d, L (mm). Sketch on the XY plane, hole centre on
the origin, extruded +Z by t. Exactly the geometry abaqus_lug.py draws natively, so both paths can be
compared.

Run once:   python examples/lug/make_inventor_template.py
Needs Inventor (tested with 2026) and pywin32. Inventor's API uses cm internally: hence the /10.
"""
import os
import sys

import win32com.client

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "cad", "lug_template.ipt")

# Inventor enum values (read from Autodesk.Inventor.Interop.dll, Inventor 2026)
kPartDocumentObject = 12290
kMetricSystemOfMeasure = 8962
kMillimeterLengthUnits = 11269
kVerticalDim = 19202
kJoinOperation = 20481
kPositiveExtentDirection = 20993

START = {"R": 20.0, "t": 8.0, "d": 10.0, "L": 40.0}


def main(out=OUT):
    try:
        app = win32com.client.GetActiveObject("Inventor.Application")
    except Exception:
        app = win32com.client.Dispatch("Inventor.Application")
    app.SilentOperation = True
    tpl = app.FileManager.GetTemplateFile(kPartDocumentObject, kMetricSystemOfMeasure)
    doc = app.Documents.Add(kPartDocumentObject, tpl, False)
    doc.UnitsOfMeasure.LengthUnits = kMillimeterLengthUnits
    cd = doc.ComponentDefinition
    tg = app.TransientGeometry
    user = cd.Parameters.UserParameters
    for k, v in START.items():
        user.AddByExpression(k, f"{v} mm", "mm")

    R, d, L = START["R"] / 10, START["d"] / 10, START["L"] / 10          # cm
    sk = cd.Sketches.Add(cd.WorkPlanes.Item(3))                           # XY plane
    origin = sk.AddByProjectingEntity(cd.WorkPoints.Item(1))
    arc = sk.SketchArcs.AddByCenterStartEndPoint(tg.CreatePoint2d(0, 0), tg.CreatePoint2d(R, 0), tg.CreatePoint2d(-R, 0), True)
    l1 = sk.SketchLines.AddByTwoPoints(arc.StartSketchPoint, tg.CreatePoint2d(R, -L))
    l2 = sk.SketchLines.AddByTwoPoints(l1.EndSketchPoint, tg.CreatePoint2d(-R, -L))
    l3 = sk.SketchLines.AddByTwoPoints(l2.EndSketchPoint, arc.EndSketchPoint)
    hole = sk.SketchCircles.AddByCenterRadius(arc.CenterSketchPoint, d / 2)

    gc = sk.GeometricConstraints
    gc.AddCoincident(arc.CenterSketchPoint, origin)
    gc.AddVertical(l1)
    gc.AddHorizontal(l2)
    gc.AddVertical(l3)
    gc.AddTangent(l1, arc)
    gc.AddTangent(l3, arc)

    dc = sk.DimensionConstraints
    dc.AddRadius(arc, tg.CreatePoint2d(R * 0.7, R * 0.7)).Parameter.Expression = "R"
    dc.AddDiameter(hole, tg.CreatePoint2d(d, d)).Parameter.Expression = "d"
    dc.AddTwoPointDistance(arc.CenterSketchPoint, l2.StartSketchPoint, kVerticalDim,
                           tg.CreatePoint2d(R * 1.3, -L / 2)).Parameter.Expression = "L"

    prof = sk.Profiles.AddForSolid()
    ext = cd.Features.ExtrudeFeatures.CreateExtrudeDefinition(prof, kJoinOperation)
    ext.SetDistanceExtent("t", kPositiveExtentDirection)
    cd.Features.ExtrudeFeatures.Add(ext)
    doc.Update()

    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.exists(out):
        os.remove(out)
    doc.SaveAs(out, False)
    vol = cd.MassProperties.Volume * 1e3
    doc.Close(True)
    print(f"written {out}  volume {vol:.1f} mm^3 at {START}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else OUT)
