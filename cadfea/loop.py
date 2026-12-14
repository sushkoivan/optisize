"""The calibrated design loop.

    1. optimise the design on the hand calc x correction factors   (cheap, milliseconds)
    2. build that design in CAD, export STEP                         (seconds)
    3. run FEA on the STEP                                           (minutes)
    4. correction factor c = FEA response / hand-calc response at that design
    5. repeat until c stops changing and the FEA margin sits in [target, target + band]

The hand calc carries the *trend* (how stress scales with each dimension), the FEA carries the
*level* (stress concentrations, load paths the hand calc does not know). Every final number is an
FEA number at the final design, not an extrapolation.
"""
from __future__ import annotations

import math
import os
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np

from .cad.base import CadBackend, NoCad
from .design import Design, Variable, merged
from .fea.base import FeaBackend


class Problem:
    """Describe your part by subclassing this.

    variables  design variables the loop may change
    fixed      everything else the CAD and FEA need (loads, fixed dimensions, material)
    objective  what to minimise, usually mass
    screen     hand-calc estimates of the responses the FEA also returns (same keys)
    margins    margins of safety from a responses dict (works on screen or FEA responses)
    """

    variables: List[Variable] = []
    fixed: Dict[str, float] = {}

    def objective(self, p: Dict[str, float]) -> float:
        raise NotImplementedError

    def screen(self, p: Dict[str, float]) -> Dict[str, float]:
        raise NotImplementedError

    def margins(self, responses: Dict[str, float], p: Dict[str, float]) -> Dict[str, float]:
        raise NotImplementedError

    def constraints(self, p: Dict[str, float]) -> Dict[str, float]:
        """Extra geometric rules as g(p) >= 0 (e.g. minimum edge distance). Optional."""
        return {}


@dataclass
class LoopResult:
    design: Design
    converged: bool
    history: List[Dict]
    mesh_check: Optional[Dict] = None
    reason: str = ""
    best_iter: Optional[int] = None
    n_fea: int = 0

    @property
    def final(self) -> Dict:
        """History entry of the returned design (in linear mode not always the last one tried)."""
        if self.best_iter is None:
            return self.history[-1]
        return next(h for h in self.history if h["iter"] == self.best_iter)


@dataclass
class CalibratedLoop:
    """correction = "scalar": c is one number per response, measured at the last design. Cheap (one FEA
                    per iteration). It corrects the LEVEL of the hand calc but not its trend: a variable that
                    changes c (e.g. a width that changes the stress concentration) is not re-optimised.
       correction = "linear": c(x) = c_k + grad c . (x - x_k), the gradient from one extra FEA per variable
                    (finite differences), optimised inside a trust region. First-order model management
                    (Alexandrov, Dennis, Lewis & Torczon 1998): the corrected hand calc matches the FEA in value
                    AND slope at x_k, so the loop converges to the optimum of the FEA model, not of the hand calc.
    """
    problem: Problem
    fea: FeaBackend
    cad: CadBackend = field(default_factory=NoCad)
    workdir: str = "runs"
    correction: str = "scalar"  # "scalar" or "linear"
    ms_target: float = 0.0      # required margin of safety on the FEA
    ms_band: float = 0.03       # accept FEA margins in [target, target + band] (not over-designed)
    ms_buffer: float = 0.01     # the screen aims this much above target
    c_tol: float = 0.02         # the correction model must predict the FEA to within this
    step_tol: float = 0.02      # linear: converged when the design moves less than this (normalised variables)
    fd_step: float = 0.10       # linear: finite-difference step (normalised variables)
    trust0: float = 0.30        # linear: first trust-region radius (normalised variables)
    trust_min: float = 0.02     # linear: stop when the trust region is smaller than this
    obj_tol: float = 0.005      # linear: stop when an accepted step improves the objective by less than this
    max_iter: int = 8
    n_starts: int = 8
    mesh: float = 1.0           # mesh factor passed to the FEA script for the loop runs (smaller = finer)
    mesh_check: bool = True     # re-run the final design with a finer mesh
    mesh_check_factor: float = 0.5  # the check uses mesh x this
    mesh_tol: float = 0.05      # the quoted responses may move at most this much on the finer mesh
    verbose: bool = True

    def __post_init__(self):
        if self.correction not in ("scalar", "linear"):
            raise ValueError("correction must be 'scalar' or 'linear'")
        self.cm: Dict[str, tuple] = {}          # response -> (c_k, grad (normalised), u_k)
        self.history: List[Dict] = []
        self._cache: Dict[str, Dict] = {}
        self.n_fea = 0

    @property
    def c(self) -> Dict[str, float]:            # correction factors at the last verified design
        return {k: v[0] for k, v in self.cm.items()}

    # ------------------------------------------------------------------ screen
    def _unit(self, p) -> np.ndarray:
        return np.array([v.to_unit(p[v.name]) for v in self.problem.variables])

    def c_at(self, p) -> Dict[str, float]:
        u = self._unit(p)
        return {k: max(c0 + float(g @ (u - u0)), 1e-3) for k, (c0, g, u0) in self.cm.items()}

    def corrected(self, p):
        s = self.problem.screen(p)
        c = self.c_at(p)
        return {k: v * c.get(k, 1.0) for k, v in s.items()}

    def _g(self, x_unit):
        """All constraints as g >= 0 in normalised variables (margins minus the screen aim)."""
        V = self.problem.variables
        d = Design.from_vector(V, [v.from_unit(u) for v, u in zip(V, x_unit)])
        p = merged(d, self.problem.fixed)
        ms = self.problem.margins(self.corrected(p), p)
        g = [m - (self.ms_target + self.ms_buffer) for m in ms.values()]
        g += list(self.problem.constraints(p).values())
        return np.array(g)

    def optimise(self, x0: Design, trust: Optional[float] = None) -> Design:
        from scipy.optimize import minimize

        V = self.problem.variables
        f_ref = self.problem.objective(merged(Design({v.name: v.start for v in V}), self.problem.fixed))

        def f(u):
            d = Design.from_vector(V, [v.from_unit(ui) for v, ui in zip(V, u)])
            return self.problem.objective(merged(d, self.problem.fixed)) / f_ref

        u0 = np.array([v.to_unit(x0[v.name]) for v in V])
        if trust is None:
            bounds = [(0.0, 1.0)] * len(V)
        else:
            bounds = [(max(0.0, u - trust), min(1.0, u + trust)) for u in u0]
        lo, hi = np.array([b[0] for b in bounds]), np.array([b[1] for b in bounds])
        rng = np.random.default_rng(0)
        starts = [np.clip(u0, lo, hi)] + [lo + (hi - lo) * rng.uniform(0.05, 0.95, len(V)) for _ in range(self.n_starts - 1)]
        best = None
        for s0 in starts:
            r = minimize(f, s0, method="SLSQP", bounds=bounds,
                         constraints=[{"type": "ineq", "fun": self._g}], options={"maxiter": 300, "ftol": 1e-10})
            feas = np.all(self._g(r.x) >= -1e-6)
            if feas and (best is None or r.fun < best.fun):
                best = r
        if best is None:
            if trust is not None:            # nothing feasible inside the trust region: search the whole box
                return self.optimise(x0, None)
            raise RuntimeError("no feasible design on the screen: widen the bounds or check the hand calc")
        return Design.from_vector(V, [v.from_unit(u) for v, u in zip(V, best.x)])

    # ------------------------------------------------------------------ CAD + FEA
    def verify(self, d: Design, tag: str, mesh_factor: Optional[float] = None) -> Dict:
        mesh_factor = self.mesh if mesh_factor is None else mesh_factor
        key = f"{d.key()}_{mesh_factor}"
        if key in self._cache:
            return self._cache[key]
        p = merged(d, self.problem.fixed)
        t0 = time.time()
        cad = self.cad.build(p, os.path.join(self.workdir, "cad"), tag)
        t_cad = time.time() - t0
        fea = self.fea.evaluate(p, os.path.join(self.workdir, "fea"), tag, step_file=cad.step_file, mesh_factor=mesh_factor)
        self.n_fea += 1
        out = {"cad": cad, "fea": fea, "t_cad": t_cad, "t_fea": time.time() - t0 - t_cad}
        self._cache[key] = out
        return out

    def _c_measured(self, d: Design, r) -> Dict[str, float]:
        scr = self.problem.screen(merged(d, self.problem.fixed))
        fea = r["fea"].responses
        return {k: fea[k] / scr[k] for k in scr if k in fea and scr[k] != 0}

    def _gradient(self, d: Design, c0: Dict[str, float], it: int) -> Dict[str, np.ndarray]:
        """dc/du by one-sided finite differences, one extra CAD + FEA run per variable."""
        V = self.problem.variables
        u0 = self._unit(d)
        grads = {k: np.zeros(len(V)) for k in c0}
        runs = []
        for i, v in enumerate(V):
            h = self.fd_step if u0[i] + self.fd_step <= 1.0 else -self.fd_step
            u = u0.copy()
            u[i] += h
            dp = Design.from_vector(V, [w.from_unit(x) for w, x in zip(V, u)])
            r = self.verify(dp, f"it{it:02d}_fd{i}_{dp.key()}")
            ci = self._c_measured(dp, r)
            for k in grads:
                grads[k][i] = (ci[k] - c0[k]) / h
            runs.append({"design": dict(dp), "c": ci, "fea": r["fea"].responses})
        self._log("    gradient of c (per unit normalised variable): "
                  + "; ".join(f"{k} " + ", ".join(f"d/d{v.name} {g[i]:+.3f}" for i, v in enumerate(V)) for k, g in grads.items()))
        return grads, runs

    def _log(self, msg):
        if self.verbose:
            print(msg, flush=True)

    # ------------------------------------------------------------------ loop
    def run(self) -> LoopResult:
        V = self.problem.variables
        d = Design({v.name: v.start for v in V})
        converged, reason = False, "max_iter reached"
        trust = self.trust0
        u_prev = None
        best = None                              # best FEA-verified design so far (linear mode)
        for it in range(1, self.max_iter + 1):
            linear = self.correction == "linear"
            use_trust = linear and bool(self.cm)
            center = best["d"] if (linear and best) else d
            d = self.optimise(center, trust if use_trust else None)
            p = merged(d, self.problem.fixed)
            tag = f"it{it:02d}_{d.key()}"
            self._log(f"[{it}] screen optimum: {d.label()}  objective {self.problem.objective(p):.5g}"
                      + (f"  (trust radius {trust:.2f})" if use_trust else "") + "  -> CAD + FEA ...")
            r = self.verify(d, tag)
            c_pred = self.c_at(p) if self.cm else {}
            ms_scr = self.problem.margins(self.corrected(p), p)
            c_new = self._c_measured(d, r)
            fea = r["fea"].responses
            ms_fea = self.problem.margins(fea, p)
            ms_min = min(ms_fea.values())
            obj = self.problem.objective(p)
            err = max((abs(c_pred[k] / c_new[k] - 1) for k in c_new if k in c_pred), default=math.inf)
            u = self._unit(p)
            step = float(np.max(np.abs(u - u_prev))) if u_prev is not None else math.inf
            entry = {
                "iter": it, "design": dict(d), "objective": obj,
                "cad_volume_mm3": r["cad"].volume_mm3, "screen": self.problem.screen(p), "c_pred": c_pred, "c_new": c_new,
                "fea": fea, "ms_screen": ms_scr, "ms_fea": ms_fea, "ms_fea_min": ms_min, "dc": err, "step": step,
                "trust": trust if use_trust else None, "accepted": True, "n_fea": self.n_fea,
                "files": dict(r["fea"].files, **({"step": r["cad"].step_file} if r["cad"].step_file else {})),
                "info": r["fea"].info, "t_cad_s": round(r["t_cad"], 1), "t_fea_s": round(r["t_fea"], 1),
            }
            self.history.append(entry)
            self._log(f"    FEA {', '.join(f'{k} {v:.4g}' for k, v in fea.items())}  |  c {', '.join(f'{k} {v:.3f}' for k, v in c_new.items())}"
                      f"  |  MS_FEA min {ms_min:+.3f}  |  prediction error {err:.3f}  |  step {step:.3f}")
            feasible = ms_min >= self.ms_target - 1e-9
            in_band = feasible and ms_min <= self.ms_target + self.ms_band

            if not linear:                      # ---- scalar correction
                if in_band and err <= self.c_tol:
                    converged, reason = True, f"FEA margin {ms_min:+.3f} in band, correction factor stable ({err:.3f})"
                elif in_band and it >= 2:
                    converged, reason = True, f"FEA margin {ms_min:+.3f} in band (correction still moving {err:.3f})"
                if converged:
                    best = {"d": d, "entry": entry}
                    break
                self.cm = {k: (c_new[k], np.zeros(len(V)), u) for k in c_new}
                u_prev = u
                continue

            # ---- linear correction: trust region with step acceptance on the FEA result
            have_feasible = best is not None and best["feasible"]
            accept = (not have_feasible) or (feasible and obj < best["obj"])
            gain = (best["obj"] - obj) / best["obj"] if have_feasible and accept else 0.0
            entry["accepted"] = accept
            if accept:
                prev = best
                best = {"d": d, "u": u, "obj": obj, "feasible": feasible, "in_band": in_band, "entry": entry}
                if in_band and prev is not None and prev["feasible"] and (gain < self.obj_tol or step <= self.step_tol):
                    converged, reason = True, (f"FEA margin {ms_min:+.3f} in band, last accepted step gained only "
                                               f"{gain:.2%} (step {step:.3f})")
                    break
                grads, runs = self._gradient(d, c_new, it)
                entry["fd_runs"] = runs
                self.cm = {k: (c_new[k], grads[k], u) for k in c_new}
                if c_pred:
                    trust = min(0.5, 2 * trust) if err <= 2 * self.c_tol else max(self.trust_min, trust / 2)
                u_prev = u
            else:
                trust = trust / 2
                self._log(f"    step rejected (FEA {'infeasible' if not feasible else 'not lighter'}): trust radius -> {trust:.3f}")
                if best["in_band"] and step <= self.step_tol:
                    converged, reason = True, (f"the model proposes the best verified design again (step {step:.3f}): "
                                               f"converged there (MS {best['entry']['ms_fea_min']:+.3f})")
                    break
                if trust < self.trust_min:
                    if best["in_band"]:
                        converged, reason = True, f"trust region collapsed at the best verified design (MS {best['entry']['ms_fea_min']:+.3f})"
                    else:
                        reason = "trust region collapsed, best design not in the margin band"
                    break
        if best is None:
            best = {"d": d, "entry": self.history[-1]}
        res = LoopResult(design=best["d"], converged=converged, history=self.history, reason=reason,
                         best_iter=best["entry"]["iter"])
        if converged and self.mesh_check:
            res.mesh_check = self.check_mesh(best["d"], best["entry"])
        res.n_fea = self.n_fea
        self._log(f"done after {self.n_fea} CAD + FEA runs: {reason}")
        return res

    def check_mesh(self, d: Design, entry: Dict) -> Dict:
        """Same design, finer mesh. If the quoted responses move more than ~5 %, the mesh is too coarse."""
        coarse = entry["fea"]
        mf = self.mesh * self.mesh_check_factor
        fine_r = self.verify(d, f"final_{d.key()}_m{round(mf * 1000)}", mesh_factor=mf)
        fine = fine_r["fea"].responses
        change = {k: fine[k] / coarse[k] - 1 for k in coarse if k in fine and coarse[k]}
        p = merged(d, self.problem.fixed)
        out = {"mesh_factor": mf, "mesh_factor_loop": self.mesh, "coarse": coarse, "fine": fine, "change": change,
               "ms_fine": self.problem.margins(fine, p), "info": fine_r["fea"].info, "files": fine_r["fea"].files}
        calibrated = [k for k in change if k in self.c]
        out["ok"] = all(abs(change[k]) <= self.mesh_tol for k in calibrated)
        self._log("mesh check: " + ", ".join(f"{k} {v:+.1%}" for k, v in change.items())
                  + ("  OK" if out["ok"] else f"  NOT CONVERGED (> {self.mesh_tol:.0%}): refine the base mesh"))
        return out
