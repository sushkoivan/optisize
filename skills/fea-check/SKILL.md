---
name: fea-check
description: "Verify an FEA result before trusting it: mesh convergence study, comparison with a textbook stress-concentration case, equilibrium and geometry checks, element-nodal vs integration-point peaks, and publication-style figures. Use when an FEA number is about to go into a design decision or report, or when the user asks whether a result is mesh converged or correct."
---

# Check an FEA result

Examples: `${CLAUDE_PLUGIN_ROOT}/examples/plate_hole/` (validation against Heywood), `${CLAUDE_PLUGIN_ROOT}/examples/lug/mesh_study.py`, figures in `${CLAUDE_PLUGIN_ROOT}/examples/make_figures.py`.

## Checklist

1. **Equilibrium:** sum of reaction forces = applied load (within about 1 %). If not, the load is not where you think.
2. **Geometry:** meshed bounding box = parameters (catches cm vs mm, a CAD template that did not update, a wrong parameter name).
3. **Mesh convergence:** at least 4 levels of the mesh factor down to the finest affordable. Plot the peak vs element count, relative to the finest. Pick the coarsest level within about 1 %. A single coarse level can be far off: the plate case was +11 % at mesh factor 1 and 0.1 % at 0.25.
4. **Peak position:** element-nodal (extrapolated to the surface) for stress raisers; report the integration-point value next to it. Integration points read low near a notch.
5. **Textbook case** with the same element type and seeding rule: plate with a hole, K<sub>tn</sub> = 2 + (1 − d/W)³ (Heywood, in Pilkey & Pilkey, *Peterson's Stress Concentration Factors*). Expect a few % above it in 3D.
6. **CAD path:** same design from STEP and drawn natively should agree (the lug: 0.08 %).
7. **Final design:** re-run at half the element size; the loop does this (`mesh_check`, flags > 5 %).

Say plainly which checks were not done.

## Figures

Use `optisize.plotstyle` (`S.apply()`, then `S.panel`, `S.integer_xticks`, `S.log_xticks`, `S.plain_y`):
- serif text, ticks inward on all four sides, no chart titles (captions instead), panel letters (a), (b), (c)
- every axis: quantity, symbol and unit in brackets, e.g. `Peak $\sigma_\mathrm{vM}$ vs. finest mesh (%)`
- black and grey for data, one accent colour; filled vs open markers for two variants of the same thing
- one shared legend above the panels if it would cover data
- no offset notation on axes, round legend steps on contour plots, one colour scale for pictures that are compared
- look at every figure before handing it over: overlapping labels, clipped text and legend markers that look like data are the usual faults
