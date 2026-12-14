"""Abaqus backend: runs a case script in Abaqus/CAE without the GUI, one process per design point.

Protocol between this runner and the case script (the script runs inside Abaqus Python, 2.7 in
Abaqus <= 2023, 3.x from 2024, so it must work in both):

    abaqus cae noGUI=<case script> -- input.json result.json

input.json   {"params": {...}, "step_file": path or null, "job": "<tag>", "mesh_factor": 1.0,
              "cpus": 4, "kernel_dir": "<path of optisize/fea/kernel>"}
result.json  {"responses": {...}, "files": {...}, "info": {...}}  written by the script

The case script adds kernel_dir to sys.path and uses abq_kernel for the common steps (STEP import,
bounding-box check against the parameters, job run, odb extraction, contour picture).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from typing import Optional

from .base import FeaBackend, FeaError, FeaResult

KERNEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kernel")


def find_abaqus() -> str:
    """ABAQUS_CMD env variable, else `abaqus` on PATH, else the default Windows install."""
    env = os.environ.get("ABAQUS_CMD")
    if env:
        return env
    on_path = shutil.which("abaqus")
    if on_path:
        return on_path
    win = r"C:\SIMULIA\Commands\abaqus.bat"
    if os.path.exists(win):
        return win
    raise FeaError("Abaqus not found: set ABAQUS_CMD to your abaqus command (e.g. C:\\SIMULIA\\Commands\\abaqus.bat)")


class AbaqusFea(FeaBackend):
    name = "abaqus"

    def __init__(self, script: str, abaqus_cmd: Optional[str] = None, cpus: int = 4,
                 timeout_s: float = 3600, keep_odb: bool = True):
        self.script = os.path.abspath(script)
        if not os.path.exists(self.script):
            raise FileNotFoundError(self.script)
        self.cmd = abaqus_cmd or find_abaqus()
        self.cpus = cpus
        self.timeout_s = timeout_s
        self.keep_odb = keep_odb

    def evaluate(self, params, workdir, tag, step_file=None, mesh_factor=1.0):
        jobdir = os.path.abspath(os.path.join(workdir, tag))
        os.makedirs(jobdir, exist_ok=True)
        inp, res = os.path.join(jobdir, "input.json"), os.path.join(jobdir, "result.json")
        if os.path.exists(res):
            os.remove(res)
        with open(inp, "w") as f:
            json.dump({"params": params, "step_file": os.path.abspath(step_file) if step_file else None,
                       "job": tag, "mesh_factor": mesh_factor, "cpus": self.cpus, "kernel_dir": KERNEL_DIR}, f, indent=1)
        t0 = time.time()
        try:
            p = subprocess.run([self.cmd, "cae", f"noGUI={self.script}", "--", "input.json", "result.json"],
                               cwd=jobdir, capture_output=True, text=True, timeout=self.timeout_s)
        except subprocess.TimeoutExpired:
            raise FeaError(f"{tag}: Abaqus timed out after {self.timeout_s:.0f} s")
        log = (p.stdout or "") + (p.stderr or "")
        with open(os.path.join(jobdir, "cae.log"), "w") as f:
            f.write(log)
        if not os.path.exists(res):
            hint = " (licence?)" if "icens" in log else ""
            raise FeaError(f"{tag}: no result.json{hint}. Last output:\n{log[-1500:]}")
        with open(res) as f:
            out = json.load(f)
        if out.get("error"):
            raise FeaError(f"{tag}: {out['error']}")
        out.setdefault("info", {})["wall_s"] = round(time.time() - t0, 1)
        if not self.keep_odb and out.get("files", {}).get("odb"):
            try:
                os.remove(out["files"]["odb"])
            except OSError:
                pass
        return FeaResult(responses=out["responses"], files=out.get("files", {}), info=out["info"])


def contour(odb: str, png: str, view: str = "Iso", vmin=None, vmax=None, average: bool = False,
            abaqus_cmd: Optional[str] = None, timeout_s: float = 600) -> str:
    """Redraw the von Mises picture of an existing odb, e.g. to put several designs on one colour scale."""
    odb, png = os.path.abspath(odb), os.path.abspath(png)
    if os.path.exists(png):
        os.remove(png)
    args = os.path.join(os.path.dirname(odb), "replot_args.json")
    with open(args, "w") as f:
        json.dump({"odb": odb, "png": png, "view": view, "vmin": vmin, "vmax": vmax, "average": average,
                   "kernel_dir": KERNEL_DIR}, f)
    p = subprocess.run([abaqus_cmd or find_abaqus(), "cae", f"noGUI={os.path.join(KERNEL_DIR, 'replot.py')}", "--", args],
                       cwd=os.path.dirname(odb), capture_output=True, text=True, timeout=timeout_s)
    if not os.path.exists(png):
        raise FeaError(f"no picture written. Last output:\n{((p.stdout or '') + (p.stderr or ''))[-1500:]}")
    return png
