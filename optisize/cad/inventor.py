"""Autodesk Inventor backend (Windows, COM through pywin32).

Works with any part (.ipt) that has named *user parameters*: the loop sets the parameters, Inventor
updates the model, the part is exported to STEP and its volume and bounding box are read back.
Your own template stays untouched: every design point is saved as a copy.

Inventor's API works in centimetres internally; everything here is converted to mm.
"""
from __future__ import annotations

import os
import shutil
from typing import Dict, Optional

from .base import CadBackend, CadResult


def _inventor(visible: bool = False):
    import win32com.client  # pywin32

    try:
        app = win32com.client.GetActiveObject("Inventor.Application")
    except Exception:
        app = win32com.client.Dispatch("Inventor.Application")
    app.Visible = visible
    app.SilentOperation = True        # no dialogs (e.g. a Vault login prompt) blocking the loop
    return app


class InventorCad(CadBackend):
    name = "inventor"

    def __init__(self, template_ipt: str, units: Optional[Dict[str, str]] = None, visible: bool = False):
        """template_ipt: part with user parameters named like the loop parameters.
        units: unit per parameter for the expression, default "mm" (e.g. {"angle": "deg"}).
        Parameters that the part does not have are skipped (they may be loads, used by the FEA only)."""
        self.template = os.path.abspath(template_ipt)
        if not os.path.exists(self.template):
            raise FileNotFoundError(self.template)
        self.units = units or {}
        self.app = _inventor(visible)

    def build(self, params, workdir, tag):
        workdir = os.path.abspath(workdir)            # Inventor rejects relative paths (E_INVALIDARG)
        os.makedirs(workdir, exist_ok=True)
        ipt =os.path.join(workdir, f"{tag}.ipt")
        stp = os.path.join(workdir, f"{tag}.stp")
        shutil.copyfile(self.template, ipt)
        doc = self.app.Documents.Open(ipt, False)
        try:
            user = doc.ComponentDefinition.Parameters.UserParameters
            names = {user.Item(i).Name for i in range(1, user.Count + 1)}
            used = {}
            for k, v in params.items():
                if k in names:
                    user.Item(k).Expression = f"{float(v):.6g} {self.units.get(k, 'mm')}"
                    used[k] = float(v)
            doc.Update()
            if not doc.ComponentDefinition.SurfaceBodies.Count:
                raise RuntimeError(f"Inventor produced no solid for {used}")
            doc.Save()
            doc.SaveAs(stp, True)                      # SaveCopyAs with a .stp name = STEP export
            mp = doc.ComponentDefinition.MassProperties
            vol_mm3 = mp.Volume * 1e3                  # cm^3 -> mm^3
            rb = doc.ComponentDefinition.RangeBox
            bbox = [[rb.MinPoint.X * 10, rb.MinPoint.Y * 10, rb.MinPoint.Z * 10],
                    [rb.MaxPoint.X * 10, rb.MaxPoint.Y * 10, rb.MaxPoint.Z * 10]]
        finally:
            doc.Close(True)
        return CadResult(step_file=stp, volume_mm3=vol_mm3, bbox_mm=bbox, extra={"ipt": ipt, "set": used})
