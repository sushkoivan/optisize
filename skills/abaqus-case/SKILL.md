---
name: abaqus-case
description: "Write, run or debug an Abaqus/CAE noGUI Python case script that builds or imports (STEP) a part, meshes, loads, solves and returns results as JSON, using the optisize kernel. Use when scripting Abaqus from Python, when an Abaqus script fails with odd TypeErrors (unicode, sum, job name), or when extracting peak stresses from an odb."
---

# Abaqus case scripts

Template: `${CLAUDE_PLUGIN_ROOT}/examples/lug/abaqus_lug.py`. Kernel: `${CLAUDE_PLUGIN_ROOT}/optisize/fea/kernel/abq_kernel.py` (read it, it is short).

## Protocol

`AbaqusFea(script).evaluate(params, workdir, tag, step_file, mesh_factor)` runs
`abaqus cae noGUI=script -- input.json result.json` in `workdir/tag/`.

- `input.json`: `params`, `step_file` (or null), `job`, `mesh_factor`, `cpus`, `kernel_dir`
- the script ends with `K.run_case(main)`; `main(inp)` returns `{"responses": {...}, "files": {...}, "info": {...}}`
- any exception lands in `result.json` as `"error"` and is raised on the Python side as `FeaError`

Script skeleton:
```python
import json, sys
sys.path.insert(0, json.load(open(sys.argv[-2]))["kernel_dir"])
import abq_kernel as K
from abaqus import mdb
from abaqusConstants import *

def main(inp):
    P, mf = inp["params"], inp["mesh_factor"]
    m = mdb.Model(name="M")
    p = K.import_step(m, inp["step_file"], "PART") if inp["step_file"] else build_native(m, P)
    # partition, material, section, mesh (sizes scaled by mf), K.check_bbox(p, expected)
    # assembly, step, BCs, loads (select faces by bounding box from the parameters)
    odb = K.run_job("M", inp["job"], inp["cpus"])
    pk = K.max_mises(odb)                      # element-nodal peak + integration-point value
    # check equilibrium: sum of RF = applied load (bulkDataBlocks)
    png = K.contour_png(odb, inp["job"] + ".png", view="Front")
    return {"responses": {"peak_mises": pk["value"]}, "files": {"odb": odb, "png": png},
            "info": {"n_elements": pk["n_elements"], "peak_at": pk["at"]}}

K.run_case(main)
```

## Gotchas (each one cost a failed run)

Abaqus up to 2023 runs **Python 2.7** inside CAE:
- no f-strings, no type hints; use `"%s" % x`
- strings from JSON are `unicode`: wrap every name, path and key passed to Abaqus in `str()` (job name, model name, file names, `session.views[str(view)]`)
- CAE replaces some builtins: `sum()` refuses generators, and `round()`/`abs()` misbehave. Use plain loops (`K._total`) and integer arithmetic.
- `mdb.openStep` exists only after `from caeModules import *` (the kernel does this)
- job names may not contain dots: build tags like `m700`, not `m0.7`
- keyword is `distributionType=UNIFORM` / `FIELD`, not `distribution`
- json-dump Abaqus floats with `default=float` and write the file in one go (the kernel does this)

Results:
- iterate odb values with `field.bulkDataBlocks` (numpy). The per-value Python loop took over an hour at 200k elements.
- judge the **element-nodal** peak (`peak_stress(..., position="ELEMENT_NODAL")`): integration points sit below the surface and read 2 to 11 % low at a notch
- for pictures use `average=False` so the legend maximum equals the quoted peak; fixed `vmin`/`vmax` give banded contours with round steps and make designs comparable

Loads and checks:
- distributed bearing load: `m.ExpressionField(...)` + `Pressure(distributionType=FIELD, field=...)`; positive pressure pushes into the solid
- always check the clamp reaction equals the applied load (within about 1 %) and the bounding box equals the parameters
- seed the stress raiser explicitly (`seedEdgeBySize(..., constraint=FINER)`) and scale every size by `mesh_factor`

Redraw a picture later without re-solving: `optisize.fea.contour(odb, png, view, vmin, vmax)`.
