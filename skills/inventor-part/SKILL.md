---
name: inventor-part
description: "Create or drive a parametric Autodesk Inventor part from Python through COM (pywin32): add user parameters, sketch and extrude, set parameter values, update, export STEP, read volume and bounding box. Use when Inventor geometry has to follow numbers from a script, or when building a CAD template for the Optisize loop."
---

# Parametric Inventor parts from Python

Backend: `${CLAUDE_PLUGIN_ROOT}/optisize/cad/inventor.py` (`InventorCad(template.ipt)`). Template builder example: `${CLAUDE_PLUGIN_ROOT}/examples/lug/make_inventor_template.py`.

## How the loop uses a template

`InventorCad.build(params, workdir, tag)` copies the template, sets every **user parameter** whose name matches a loop parameter (others are skipped, e.g. loads), updates, saves the copy, exports STEP and returns volume (mm³) and bounding box (mm). The user's own template is never modified.

So a user's existing part works if its driving dimensions are user parameters with the loop's variable names. Check that first: open it, list `ComponentDefinition.Parameters.UserParameters`.

## Rules

- The API works in **cm** (lengths) and cm³ (volume) whatever the document units. Divide mm by 10 going in, multiply coming out.
- Paths must be **absolute** (a relative path gives `E_INVALIDARG`).
- `app.SilentOperation = True` so dialogs (Vault login) cannot block a run.
- Set a parameter: `UserParameters.Item("t").Expression = "6.2 mm"`, then `doc.Update()`.
- STEP export: `doc.SaveAs(path_with_.stp, True)` (save-copy-as with the extension picks the translator).
- Volume: `ComponentDefinition.MassProperties.Volume` (cm³). Bounding box: `ComponentDefinition.RangeBox` (cm).
- Close with `doc.Close(True)` (skip save prompt).
- Keep the machine awake: sleep breaks the COM session.

## Enum values (Inventor 2026 interop; check others by reflection on `Autodesk.Inventor.Interop.dll`)

| Enum | Value |
|---|---|
| kPartDocumentObject | 12290 |
| kMetricSystemOfMeasure | 8962 |
| kMillimeterLengthUnits | 11269 |
| kHorizontalDim / kVerticalDim / kAlignedDim | 19201 / 19202 / 19203 |
| kJoinOperation | 20481 |
| kPositiveExtentDirection / kSymmetricExtentDirection | 20993 / 20995 |

Do not guess enum values: two of them were wrong from memory. Read them from the DLL:
```powershell
$a=[Reflection.Assembly]::LoadFrom('C:\Program Files\Autodesk\Inventor 2026\Bin\Public Assemblies\Autodesk.Inventor.Interop.dll')
[int][Enum]::Parse($a.GetType('Inventor.DimensionOrientationEnum'),'kVerticalDim')
```

## Building a template by script

1. `Documents.Add(kPartDocumentObject, FileManager.GetTemplateFile(kPartDocumentObject, kMetricSystemOfMeasure), False)`, set mm units.
2. `UserParameters.AddByExpression(name, "20 mm", "mm")` for every variable.
3. Sketch on `WorkPlanes.Item(3)` (XY). Project the origin, add geometry, then geometric constraints (coincident, vertical, horizontal, tangent) and dimension constraints whose `Parameter.Expression` is the user parameter name.
4. `Profiles.AddForSolid()`, extrude by the parameter name (`SetDistanceExtent("t", ...)`).
5. Verify: change each parameter, update, compare volume and bounding box with the hand formula. They should agree to rounding (the lug: 7051.0 vs 7051.0 mm³). An under-constrained sketch shows up here.

Model the part in the same coordinate frame the case script uses to pick faces by bounding box.
