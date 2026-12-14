# Optisize: Claude Code plugin for CAD + FEA

![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-d97757) ![CAD: Autodesk Inventor](https://img.shields.io/badge/CAD-Autodesk%20Inventor-555) ![FEA: Abaqus](https://img.shields.io/badge/FEA-Abaqus-555) ![License: MIT](https://img.shields.io/badge/license-MIT-555)

Optisize is a Claude Code plugin that lets Claude size structural parts against finite element analysis. You give it a part, its loads, the material allowable and the factor of safety. Claude sets up three things: a hand calculation of the governing stress, a parametric CAD model in Autodesk Inventor, and an Abaqus model of the part. It then runs a closed optimisation loop until it finds the lightest design whose FEA margin of safety is just above zero.

The loop uses each analysis for what it is good at. The hand calc runs in milliseconds, so the optimiser can search the whole design space on it, but it misses stress concentrations and real load paths. The FEA captures those but takes minutes per run. Each iteration therefore:

1. optimises the design on the hand calc, multiplied by a correction factor *c*,
2. sets the resulting dimensions as Inventor user parameters and exports a STEP file,
3. imports the STEP into Abaqus, meshes, solves, and checks equilibrium and geometry,
4. updates *c* = σ<sub>FEA</sub> / σ<sub>hand</sub> at that design.

In first-order mode Claude also measures how *c* changes with each variable (one extra FEA run per variable), so the corrected hand calc matches the FEA in value and slope. The loop then converges to the optimum of the FEA model rather than that of the hand calc. A trust region keeps a step only if the FEA confirms it is feasible and lighter. The loop stops when 0 ≤ MS<sub>FEA</sub> ≤ 0.03 and the design stops moving. The final design is re-run with half the element size, so every reported number is a mesh-checked FEA result.

The plugin has two parts: four skills that tell Claude how to do each step (sizing workflow, Abaqus scripting, Inventor automation, verification), and the Python engine `optisize` that runs the loop.

```
/plugin install optisize --marketplace sushkoivan/optisize
```

| Skill | Scope |
|---|---|
| `/optisize:size-part` | full loop: inputs, hand calc, CAD template, case script, mesh study, run, report |
| `/optisize:abaqus-case` | Abaqus/CAE noGUI scripts, Python 2.7 pitfalls, odb extraction |
| `/optisize:inventor-part` | parametric Inventor parts via COM, STEP export |
| `/optisize:fea-check` | mesh convergence, textbook validation, equilibrium, figures |

Requires Windows, Python ≥ 3.9, Inventor (tested 2026), Abaqus/CAE (tested 2023). Without them: fake FEA only. Check: `python optisize/doctor.py`.

![Loop](docs/img/loop.png)

## Example: pin-loaded lug

6061-T6, pin Ø10 mm, F = 5 kN. Variables *R*, *t*. Constraints: σ<sub>vM,peak</sub> ≤ F<sub>ty</sub>/1.25, *R*/*d* ≥ 1.2. Hand calc: open-hole K<sub>tn</sub> (Heywood), deliberately wrong for a pin-loaded hole.

![Lug](docs/img/lug_contours.png)

*von Mises (MPa), C3D10, unaveraged. (a) hand-calc optimum, (b) final design.*

| | Hand calc | Scalar correction | First-order correction |
|---|---|---|---|
| *R* / *t* (mm) | 15.26 / 2.94 | 15.26 / 4.91 | 12.00 / 6.37 |
| *m* (g) | 11.97 | 19.97 | **19.04** |
| σ<sub>vM,peak</sub> FEA (MPa) | 318 | 191 | 192 |
| MS FEA | −0.395 | +0.007 | +0.003 |
| CAD + FEA runs | 1 | 3 | 11 |

c = σ<sub>FEA</sub>/σ<sub>hand</sub> = 1.55 to 1.67. First-order correction finds ∂c/∂R > 0, moves to the edge-distance limit: −4.7 % mass for 8 extra runs.

![Convergence](docs/img/loop_convergence.png)

*(a) mass, (b) min MS<sub>FEA</sub> vs cumulative runs. (c) verified designs in (R, t), iso-mass lines; + = finite-difference runs.*

## Verification

![Validation](docs/img/validation.png)

*(a) plate with hole, K<sub>tn</sub> vs Heywood. (b) plate mesh convergence, d/W = 1/3. (c) lug mesh convergence, R = 15, t = 6 mm.*

| Check | Result |
|---|---|
| K<sub>tn</sub> vs Heywood, d/W = 0.2 / 0.33 / 0.5 | +2.3 / +1.7 / +3.0 % |
| Plate, mesh 0.25 vs 0.125 | 0.1 % |
| Lug, loop mesh (0.7) vs finest | +0.9 % |
| Final designs at half element size | −1.5 % / −1.1 % |
| Inventor STEP vs native geometry | 195.48 / 195.63 MPa |
| Inventor volume vs formula | 7051.0 / 7051.0 mm³ |
| ΣRF vs applied load | < 0.2 % |

- Peaks from unaveraged element-nodal values. Integration points read 2 to 11 % low at the notch.
- Free tet mesh at factor 1: +11 % scatter. Final mesh check is mandatory (flag > 5 %).

## Method

- Scalar: c at the last design, 1 run per iteration. Corrects level, not trend.
- First order: c(x) = c<sub>k</sub> + ∇c·(x − x<sub>k</sub>), forward differences (n extra runs), trust region, step accepted only if FEA-feasible and lighter (Alexandrov et al., Struct. Optim. 15, 1998).
- MS = allowable / (applied × FoS) − 1.

## CLI

```powershell
pip install -e .[inventor,dev]
pytest
python examples/lug/run_loop.py --cad none --fea fake      # no licences
python examples/lug/make_inventor_template.py
python examples/lug/run_loop.py [--correction scalar]     # Inventor + Abaqus
python examples/plate_hole/run_validation.py
python examples/lug/mesh_study.py
python examples/make_figures.py
```

`ABAQUS_CMD` overrides the Abaqus command (default `abaqus` on PATH, then `C:\SIMULIA\Commands\abaqus.bat`).

```python
class MyPart(Problem):
    variables = [Variable("t", 2.0, 20.0, 8.0, "mm")]
    fixed = {"F": 5000.0}
    def objective(self, p):  return mass(p)
    def screen(self, p):     return {"peak_mises": hand_calc(p)}     # same key as the FEA response
    def margins(self, r, p): return {"yield": margin_of_safety(241.0, r["peak_mises"], 1.25)}

res = CalibratedLoop(MyPart(), fea=AbaqusFea("case.py"), cad=InventorCad("part.ipt"),
                     correction="linear", mesh=0.7).run()
```

Template: Inventor user parameters named as the variables. Case script protocol: `abaqus cae noGUI=case.py -- input.json result.json`, helpers in `optisize/fea/kernel/abq_kernel.py`.

## Limits

- Linear elastic, small strain. Peak stress vs yield is a demo criterion (real lugs: ESDU 91008, Bruhn D1).
- Pin load as cosine bearing pressure, no contact.
- Continuous variables, local optimum.

## Layout

```
.claude-plugin/       manifest, marketplace, icon
skills/               4 skills
optisize/               loop, variables, report, plot style, doctor
  cad/                Inventor COM backend, no-CAD backend
  fea/                Abaqus runner, fake FEA
  fea/kernel/         runs inside Abaqus (Python 2.7 / 3)
examples/lug/         hand calc, case script, template builder, driver, mesh study
examples/plate_hole/  validation
tests/                fake-FEA tests (CI)
```

MIT
