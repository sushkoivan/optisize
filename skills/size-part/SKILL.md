---
name: size-part
description: "Size or lighten a structural part (bracket, lug, plate, flange, fitting) with a closed loop of hand calc, parametric CAD (Autodesk Inventor) and FEA (Abaqus) until the FEA-verified margin of safety is just above zero. Use when the user wants an FEA-verified minimum-mass design, wants to automate Inventor + Abaqus runs from Python, or asks to optimise dimensions against stress."
argument-hint: "[part and load description]"
---

# Size a part with Optisize

The engine is the Python package at `${CLAUDE_PLUGIN_ROOT}/optisize`. A worked example (pin-loaded lug) is in `${CLAUDE_PLUGIN_ROOT}/examples/lug/`. Read its four files before writing your own: `lug.py` (hand calc), `abaqus_lug.py` (case script), `make_inventor_template.py` (CAD template), `run_loop.py` (driver).

## 1. Check the machine

```
python "${CLAUDE_PLUGIN_ROOT}/optisize/doctor.py"
```
It reports numpy/scipy/matplotlib, pywin32, the Abaqus command and the Inventor COM server, and which paths can run (fake FEA, Abaqus only, full loop). Ask before installing packages (`pip install numpy scipy matplotlib pywin32`). If Abaqus is not on PATH, set `ABAQUS_CMD`.

## 2. Get the inputs from the user (never invent them)

Ask in one batch for whatever is missing:
- material and allowable with its source (e.g. Fty 241 MPa, MMPDS), factor of safety
- limit loads and where they act, boundary conditions
- design variables with bounds and start values, fixed dimensions, geometric rules (edge distance, minimum wall)
- objective (usually mass) and whether an Inventor part already exists

## 3. Set up a work folder in the user's project

`fea_loop/<part>/` with:
- `problem.py`: a `Problem` subclass (see `lug.py`). `screen()` returns hand-calc estimates under the **same keys** the FEA returns (e.g. `peak_mises`). A simple formula with the right trend is enough: the loop corrects its level from the FEA.
- geometry: an Inventor template whose user parameters have the same names as the variables (skill `inventor-part`), or draw the geometry inside the case script.
- `case_abaqus.py`: the Abaqus case script (skill `abaqus-case`).
- `run.py`: builds `CalibratedLoop(problem, fea=AbaqusFea("case_abaqus.py"), cad=InventorCad("part.ipt") or NoCad(), correction=..., mesh=...)`, runs it, saves with `optisize.report.save` and `report.plot`.

Put the engine on the path in every script: `sys.path.insert(0, r"${CLAUDE_PLUGIN_ROOT}")`.

## 4. Before the loop

1. **One design by hand:** run `AbaqusFea.evaluate` once. Check reaction = applied load, the bounding box matches the parameters, and look at the picture.
2. **Mesh study** at the start design (pattern: `examples/lug/mesh_study.py`). Take the mesh factor whose peak is within about 1 % of the finest affordable mesh. Never use a mesh that has not been checked: a free tet mesh can be +11 % off.

## 5. Run

- `correction="linear"` (default choice): measures how the correction factor changes with each variable (one extra run per variable), trust region with step acceptance. Use it when the variables change the stress concentration.
- `correction="scalar"`: one run per iteration, only rescales the hand calc. Use it for a quick answer or when only a thickness changes.
- One run takes about 1 to 3 min. Start the loop as a background command and wait for it to finish.

## 6. Accept only a verified result

- `res.converged` is True, `0 <= MS_FEA <= 0.03`, `res.mesh_check["ok"]` is True (peak moves < 5 % on half the element size).
- If any fails, say so and say why. Do not round a failed check into a pass.
- Quote element-nodal peaks (the kernel default). Integration-point peaks read low at notches.

## 7. Report

A short table (design, mass, FEA peak, MS, number of runs) plus pictures: the contour of the final design on a fixed colour scale (`optisize.fea.contour(..., vmin, vmax)`) and the loop figure (`report.plot`). Use `optisize.plotstyle` for any new figure (skill `fea-check`). State the limits: linear elastic, load model, what the criterion does not cover.
