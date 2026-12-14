# cad-fea: Claude Code plugin for CAD + FEA

![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-d97757) ![CAD: Autodesk Inventor](https://img.shields.io/badge/CAD-Autodesk%20Inventor-555) ![FEA: Abaqus](https://img.shields.io/badge/FEA-Abaqus-555) ![License: MIT](https://img.shields.io/badge/license-MIT-555)

A Claude Code plugin that sizes structural parts with a closed loop of **hand calc, parametric CAD (Autodesk Inventor) and FEA (Abaqus)**. Claude writes the hand calc, the Inventor template and the Abaqus case script, then runs the loop: optimise on the hand calc, verify in Inventor + Abaqus, correct the hand calc with what the FEA saw, repeat until the FEA-verified margin of safety sits just above zero. Then it checks mesh convergence and reports.

```
/plugin install cad-fea --marketplace sushkoivan/cad-fea
```

Then ask, for example: *"Size this aluminium bracket for 3 kN with FoS 1.5, thickness and fillet radius free"* or run `/cad-fea:size-part`.

| Skill | What Claude does with it |
|---|---|
| `size-part` | the whole loop: inputs, hand calc, CAD, case script, mesh study, run, verified report |
| `abaqus-case` | writes and debugs Abaqus/CAE noGUI scripts (Python 2.7 pitfalls, odb extraction) |
| `inventor-part` | builds and drives parametric Inventor parts through COM, exports STEP |
| `fea-check` | mesh convergence, textbook validation, equilibrium checks, publication-style figures |

Needs: Windows, Python 3.9+, Inventor (tested 2026) and Abaqus/CAE (tested 2023) with licences. Without them the loop still runs on a fake FEA, for trying it out. Check a machine with `python cadfea/doctor.py`.

![The loop](docs/img/loop.svg)

## Example: pin-loaded aluminium lug

Minimise mass of a 6061-T6 lug (pin Ø10 mm, 5 kN) by changing head radius *R* and thickness *t*, with peak von Mises ≤ *F*<sub>ty</sub> / 1.25 and *R*/*d* ≥ 1.2. The hand calc uses the open-hole factor (Heywood), which is the wrong physics for a pin-loaded hole on purpose: the loop has to find that out.

![Lug, first and final design](docs/img/lug_contours.png)

*(a) Hand-calc optimum, checked in Abaqus: fails. (b) Final design. von Mises stress in MPa, C3D10, deformation ×1.*

| | Hand calc only | Scalar correction | First-order correction |
|---|---|---|---|
| *R* / *t* (mm) | 15.26 / 2.94 | 15.26 / 4.91 | 12.00 / 6.37 |
| Mass (g) | 11.97 | 19.97 | **19.04** |
| Peak von Mises, FEA (MPa) | 318 | 191 | 192 |
| Margin of safety, FEA | −0.395 | +0.007 | +0.003 |
| CAD + FEA runs (incl. final mesh check) | 1 | 3 | 11 |

The pin-loaded hole concentrates stress 1.55 to 1.67 times more than the open-hole formula predicts. The scalar correction fixes the level but keeps the hand calc's *R*. The first-order correction also measures how that factor changes with *R* and *t*, finds that it grows with *R*, and moves to the edge-distance limit: **4.7 % lighter** for 8 more runs.

![Loop convergence](docs/img/loop_convergence.png)

*(a) Mass and (b) lowest FEA margin of safety against cumulative CAD + FEA runs. (c) Verified designs in the (R, t) plane over lines of constant mass; crosses are the finite-difference runs for the gradient.*

## Is the FEA right?

![Validation](docs/img/validation.png)

*(a) Plate with a central hole: net-section K<sub>tn</sub> against Heywood's formula. (b) Plate mesh convergence, d/W = 1/3, mesh factor 2 to 0.125. (c) Lug mesh convergence at R = 15, t = 6 mm, mesh factor 1 to 0.35.*

| Check | Result |
|---|---|
| K<sub>tn</sub> vs Heywood, d/W = 0.2 / 0.33 / 0.5 | +2.3 / +1.7 / +3.0 % |
| Plate mesh convergence (factor 0.25 vs 0.125) | 0.1 % |
| Lug mesh factor used in the loop (0.7) vs finest | +0.9 % |
| Final designs re-run at half the element size | −1.5 % (first order), −1.1 % (scalar) |
| STEP from Inventor vs geometry drawn in Abaqus | 195.48 vs 195.63 MPa (0.08 %) |
| Inventor volume vs hand formula | 7051.0 vs 7051.0 mm³ |
| Clamp reaction vs pin load | within 0.2 % |

Two findings worth knowing:

- **Read the peak at element nodes, not integration points.** At a notch the integration points sit below the surface and read 2 to 11 % low (unconservative). The loop uses unaveraged element-nodal values.
- **A coarse free tet mesh can be off by +11 %** (panel b, mesh factor 1). Every final design is re-run at half the element size, and the loop flags it if the peak moves more than 5 %.

## Run without Claude

The engine is a plain Python package; everything above also runs from the command line.

```powershell
python -m venv .venv; .venv\Scripts\activate
pip install -e .[inventor,dev]
pytest                                              # no CAD or solver needed
python examples/lug/run_loop.py --cad none --fea fake   # try the loop without any licence
python examples/lug/make_inventor_template.py       # builds lug_template.ipt in Inventor
python examples/lug/run_loop.py                     # Inventor + Abaqus, first-order correction
python examples/lug/run_loop.py --correction scalar
python examples/plate_hole/run_validation.py        # validation runs
python examples/lug/mesh_study.py
python examples/make_figures.py                     # all figures from the saved results
```

Set `ABAQUS_CMD` if `abaqus` is not on the PATH (default `C:\SIMULIA\Commands\abaqus.bat`).

## Your own part (by hand)

Claude does this with the `size-part` skill. By hand:

1. A **part template** (`.ipt`) whose dimensions are Inventor user parameters with the same names as your variables.
2. A **case script** that Abaqus runs (`abaqus cae noGUI=case.py -- input.json result.json`): import the STEP, mesh, load, solve, return the responses. `cadfea/fea/kernel/abq_kernel.py` does the common steps (STEP import, bounding-box check against the parameters, job run, peak extraction, picture).
3. A **Problem** with the hand calc:

```python
class MyPart(Problem):
    variables = [Variable("t", 2.0, 20.0, 8.0, "mm")]
    fixed = {"F": 5000.0}
    def objective(self, p):  return mass(p)
    def screen(self, p):     return {"peak_mises": my_hand_calc(p)}   # same key the FEA returns
    def margins(self, r, p): return {"yield": margin_of_safety(241.0, r["peak_mises"], 1.25)}

res = CalibratedLoop(MyPart(), fea=AbaqusFea("case.py"), cad=InventorCad("part.ipt"),
                     correction="linear", mesh=0.7).run()
```

## Method

- **Scalar:** c = σ<sub>FEA</sub> / σ<sub>hand</sub> at the last design; one FEA per iteration. Corrects the level, not the trend.
- **First order:** c(x) = c<sub>k</sub> + ∇c · (x − x<sub>k</sub>), gradient by finite differences (one extra run per variable), optimised in a trust region. A step is kept only if the FEA confirms it is feasible and lighter (Alexandrov, Dennis, Lewis & Torczon, *Struct. Optim.* 15, 1998).
- Margin of safety: MS = allowable / (applied × FoS) − 1. Converged when 0 ≤ MS<sub>FEA</sub> ≤ 0.03.

## Limits

- Linear elastic, small strain. Peak elastic stress against yield is a demo criterion, not a lug method (use ESDU 91008 or Bruhn D1 for real lugs).
- Pin load as a cosine bearing pressure, no contact or clearance.
- Free C3D10 tet mesh: peak values need the mesh check.
- Continuous variables only; one optimum found per run (multi-start on the hand calc only).

## Layout

```
.claude-plugin/    plugin manifest, marketplace, icon
skills/            the four Claude skills
cadfea/           loop, design variables, report, plot style, doctor
  cad/             Inventor (COM) backend, no-CAD backend
  fea/             Abaqus runner, fake FEA for tests
  fea/kernel/      helpers that run inside Abaqus (Python 2.7 and 3)
examples/lug/      hand calc, Abaqus case script, Inventor template builder, loop driver, mesh study
examples/plate_hole/  validation against Heywood
tests/             loop tests with a fake FEA (run in CI)
```

MIT licence.
