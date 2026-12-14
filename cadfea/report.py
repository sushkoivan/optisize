"""Save the loop history (JSON, CSV) and draw the convergence picture."""
from __future__ import annotations

import csv
import json
import os

from .loop import LoopResult


def _jsonable(o):
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, float) and o != o:
        return None
    if isinstance(o, float) and o in (float("inf"), float("-inf")):
        return str(o)
    return o


def save(res: LoopResult, outdir: str, name: str = "loop") -> dict:
    os.makedirs(outdir, exist_ok=True)
    js = os.path.join(outdir, f"{name}_history.json")
    with open(js, "w") as f:
        json.dump(_jsonable({"converged": res.converged, "reason": res.reason, "design": res.design,
                             "best_iter": res.best_iter, "n_fea": res.n_fea,
                             "history": res.history, "mesh_check": res.mesh_check}), f, indent=1)
    cs = os.path.join(outdir, f"{name}_history.csv")
    keys_d = list(res.history[0]["design"])
    keys_r = sorted({k for h in res.history for k in h["fea"]})
    with open(cs, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["iter", *keys_d, "objective", *[f"screen_{k}" for k in keys_r], *[f"fea_{k}" for k in keys_r],
                    *[f"c_{k}" for k in keys_r], "ms_fea_min"])
        for h in res.history:
            w.writerow([h["iter"], *[f"{h['design'][k]:.4f}" for k in keys_d], f"{h['objective']:.6g}",
                        *[f"{h['screen'].get(k, float('nan')):.5g}" for k in keys_r],
                        *[f"{h['fea'].get(k, float('nan')):.5g}" for k in keys_r],
                        *[f"{h['c_new'].get(k, float('nan')):.4f}" for k in keys_r], f"{h['ms_fea_min']:+.4f}"])
    return {"json": js, "csv": cs}


def plot(res: LoopResult, png: str, objective_label: str = "Objective", response: str = None,
         ms_band=(0.0, 0.03)):
    """Three panels: (a) objective, (b) lowest margin of safety, FEA vs screen, (c) correction factor."""
    import matplotlib.pyplot as plt
    from . import plotstyle as S

    S.apply()
    H = res.history
    it = [h["iter"] for h in H]
    keys_c = sorted({k for h in H for k in h["c_new"]})
    fig, ax = plt.subplots(1, 3, figsize=(S.DOUBLE, 2.3))
    acc = [h.get("accepted", True) for h in H]

    def series(a, y, color, marker="o", ls="-", label=None):
        a.plot(it, y, ls, color=color, lw=0.8)
        a.plot([i for i, k in zip(it, acc) if k], [v for v, k in zip(y, acc) if k], marker, ls="none", color=color, mfc=color, label=label)
        a.plot([i for i, k in zip(it, acc) if not k], [v for v, k in zip(y, acc) if not k], marker, ls="none", color=color, mfc="white")

    series(ax[0], [h["objective"] for h in H], S.BLACK)
    ax[0].set_ylabel(objective_label)

    ax[1].axhspan(*ms_band, color=S.LIGHT, lw=0, label="Accepted band")
    ax[1].axhline(0, color=S.BLACK, lw=0.5)
    series(ax[1], [min(h["ms_screen"].values()) for h in H], S.GREY, "s", "--", "Hand calc $\\times\\, c$ (prediction)")
    series(ax[1], [h["ms_fea_min"] for h in H], S.ACCENT, "o", "-", "FEA (verified)")
    ax[1].set_ylabel("Lowest margin of safety (–)")

    for k, mk in zip(keys_c, "o^sv"):
        series(ax[2], [h["c_new"].get(k) for h in H], S.BLACK, mk, "-", k if len(keys_c) > 1 else None)
    ax[2].set_ylabel(r"$c = \sigma_\mathrm{FEA}\,/\,\sigma_\mathrm{hand}$ (–)" if response is None else response)
    S.plain_y(ax[2], min_span=0.1)
    if len(keys_c) > 1:
        ax[2].legend()
    for a, letter in zip(ax, "abc"):
        a.set_xlabel("Iteration (–)")
        S.integer_xticks(a, it)
        a.set_xlim(min(it) - 0.4, max(it) + 0.4)
        S.panel(a, letter)
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    hh = [Line2D([], [], color=S.ACCENT, marker="o", mfc=S.ACCENT, ls="-"),
          Line2D([], [], color=S.GREY, marker="s", mfc=S.GREY, ls="--"),
          Patch(color=S.LIGHT, lw=0)]
    ll = ["FEA (verified)", "Hand calc $\\times\\, c$ (prediction)", "Accepted band"]
    if not all(acc):
        hh.append(Line2D([], [], marker="o", ls="none", color=S.BLACK, mfc="white"))
        ll.append("Step rejected (trust region)")
    fig.legend(hh, ll, loc="upper center", ncol=len(hh), bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(w_pad=2.0, rect=(0, 0, 1, 0.88))
    fig.savefig(png)
    plt.close(fig)
    return png
