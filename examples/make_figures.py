"""Draw every figure in docs/img/ from the saved results (no solver needed).

    python examples/make_figures.py

Inputs   examples/plate_hole/results/validation.json   (run_validation.py)
         examples/lug/results/mesh_study.json          (lug/mesh_study.py)
         examples/lug/results/lug_<cad>_<fea>_<correction>_history.json   (lug/run_loop.py, both corrections)
         examples/lug/results/contours_<cad>_<fea>_linear/*.png           (Abaqus pictures copied by run_loop.py)
"""
import json
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from optisize import plotstyle as S  # noqa: E402
from optisize import report  # noqa: E402
from optisize.loop import LoopResult  # noqa: E402

S.apply()
import matplotlib  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

IMG = os.path.join(ROOT, "docs", "img")
PLATE = os.path.join(ROOT, "examples", "plate_hole", "results", "validation.json")
MESH = os.path.join(ROOT, "examples", "lug", "results", "mesh_study.json")
CASE = os.environ.get("LUG_CASE", "inventor_abaqus")   # <cad>_<fea> of the runs to draw (e.g. none_fake to try)
RES = os.path.join(ROOT, "examples", "lug", "results")
CONT = os.path.join(RES, f"contours_{CASE}_linear")


def heywood(r):
    return 2.0 + (1.0 - r) ** 3


def _convergence(ax, n, y_en, y_ip, ylabel):
    ax.axhspan(-1, 1, color=S.LIGHT, lw=0)
    ax.axhline(0, color=S.BLACK, lw=0.5)
    ax.plot(n, y_ip, "o--", color=S.GREY, mfc="white")
    ax.plot(n, y_en, "o-", color=S.BLACK, mfc=S.BLACK)
    ax.set_xscale("log")
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_xlabel("Number of elements (–)")
    ax.set_ylabel(ylabel)


def fig_validation():
    v = json.load(open(PLATE))
    m = json.load(open(MESH)) if os.path.exists(MESH) else None
    ncol = 3 if m else 2
    fig, ax = plt.subplots(1, ncol, figsize=(S.DOUBLE, 2.45))

    r = np.linspace(0.1, 0.6, 200)
    ax[0].plot(r, heywood(r), "-", color=S.ACCENT)
    k = v["kt"]
    ax[0].plot([x["d_over_W"] for x in k], [x["ktn_fea_ip"] for x in k], "o", color=S.GREY, mfc="white")
    ax[0].plot([x["d_over_W"] for x in k], [x["ktn_fea"] for x in k], "o", color=S.BLACK, mfc=S.BLACK)
    ax[0].set_xlabel(r"Hole diameter / plate width, $d/W$ (–)")
    ax[0].set_ylabel(r"Net-section factor $K_\mathrm{tn}$ (–)")
    ax[0].set_xlim(0.1, 0.6)

    c = v["convergence"]
    ref = c[-1]["ktn"]
    _convergence(ax[1], [x["n_elements"] for x in c], [100 * (x["ktn"] / ref - 1) for x in c],
                 [100 * (x["ktn_ip"] / ref - 1) for x in c], r"$K_\mathrm{tn}$ vs. finest mesh (%)")
    if m:
        rows = m["rows"]
        ref = rows[-1]["peak_mises"]
        _convergence(ax[2], [x["n_elements"] for x in rows], [100 * (x["peak_mises"] / ref - 1) for x in rows],
                     [100 * (x["peak_mises_ip"] / ref - 1) for x in rows], r"Peak $\sigma_\mathrm{vM}$ vs. finest mesh (%)")
        S.log_xticks(ax[2], [2e4, 5e4, 1e5, 2e5])
    for a, letter in zip(ax, "abc"):
        S.panel(a, letter)
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    handles = [Line2D([], [], color=S.BLACK, marker="o", mfc=S.BLACK, ls="-"),
               Line2D([], [], color=S.GREY, marker="o", mfc="white", ls="--"),
               Line2D([], [], color=S.ACCENT, ls="-"),
               Patch(color=S.LIGHT, lw=0)]
    labels = ["FEA, element-nodal peak", "FEA, integration-point peak", r"Heywood, $2 + (1 - d/W)^3$",
              r"$\pm 1\,\%$ of finest mesh"]
    fig.legend(handles, labels, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 1.0), handlelength=2.4)
    fig.tight_layout(w_pad=1.6, rect=(0, 0, 1, 0.88))
    out = os.path.join(IMG, "validation.png")
    fig.savefig(out)
    plt.close(fig)
    return out


def _load(mode):
    path = os.path.join(RES, f"lug_{CASE}_{mode}_history.json")
    return json.load(open(path))


def fig_loop():
    """(a) mass and (b) FEA margin against the cumulative number of CAD + FEA runs, both correction modes;
    (c) the path of the verified designs in the (R, t) plane over lines of constant mass."""
    sys.path.insert(0, os.path.join(ROOT, "examples", "lug"))
    from lug import FIXED, LugProblem
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    lin, sca = _load("linear"), _load("scalar")
    fig, ax = plt.subplots(1, 3, figsize=(S.DOUBLE, 2.45))
    ax[1].axhspan(0.0, 0.03, color=S.LIGHT, lw=0)
    ax[1].axhline(0, color=S.BLACK, lw=0.5)
    for h, col, mk, ls in ((sca, S.GREY, "s", "--"), (lin, S.BLACK, "o", "-")):
        H = h["history"]
        n = [e["n_fea"] for e in H]
        acc = [e.get("accepted", True) for e in H]
        for a, y in ((ax[0], [e["objective"] for e in H]), (ax[1], [e["ms_fea_min"] for e in H])):
            a.plot(n, y, ls, color=col, lw=0.8)
            a.plot([x for x, k in zip(n, acc) if k], [v for v, k in zip(y, acc) if k], mk, ls="none", color=col, mfc=col)
            a.plot([x for x, k in zip(n, acc) if not k], [v for v, k in zip(y, acc) if not k], mk, ls="none", color=col, mfc="white")
    ax[0].set_ylabel(r"Lug mass, $m$ (g)")
    ax[1].set_ylabel("Lowest margin of safety, FEA (–)")
    for a in ax[:2]:
        a.set_xlabel("Cumulative CAD + FEA runs (–)")
        a.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
        a.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())

    # (c) design space
    pts = [(e["design"]["R"], e["design"]["t"]) for h in (lin, sca) for e in h["history"]]
    pts += [(r["design"]["R"], r["design"]["t"]) for e in lin["history"] for r in e.get("fd_runs", [])]
    Rs, ts = [p[0] for p in pts], [p[1] for p in pts]
    R0, R1 = min(Rs) - 1.5, max(Rs) + 1.5
    t0, t1 = max(min(ts) - 0.6, 0.0), max(ts) + 0.6
    RR, TT = np.meshgrid(np.linspace(R0, R1, 200), np.linspace(t0, t1, 200))
    pr = LugProblem()
    MM = np.vectorize(lambda R, t: pr.objective(dict(FIXED, R=R, t=t)))(RR, TT)
    step = 5.0 if MM.max() - MM.min() > 15 else 2.0
    levels = np.arange(np.ceil(MM.min() / step) * step, MM.max(), step)
    cs = ax[2].contour(RR, TT, MM, levels=levels, colors=S.LIGHT, linewidths=0.6)
    def spots_at(frac):                              # labels in one column, inside the frame
        R_lab = R0 + frac * (R1 - R0)
        m_per_t = pr.objective(dict(FIXED, R=R_lab, t=1.0))
        return [(R_lab, lv / m_per_t) for lv in levels if t0 + 0.1 * (t1 - t0) < lv / m_per_t < t1 - 0.1 * (t1 - t0)]

    def clearance(sp):                               # nearest data point to any label, in axes fractions
        if not sp:
            return -1.0
        return min(np.hypot((a - R) / (R1 - R0), (b - t) / (t1 - t0)) for a, b in sp for R, t in pts)
    spots = max((spots_at(f) for f in (0.08, 0.3, 0.5, 0.7, 0.9)), key=clearance)
    ax[2].clabel(cs, fmt=lambda v: f"{v:.0f} g", fontsize=6.5, colors=S.GREY, manual=spots, inline_spacing=2)
    for e in lin["history"]:
        for r in e.get("fd_runs", []):
            ax[2].plot([e["design"]["R"], r["design"]["R"]], [e["design"]["t"], r["design"]["t"]], ":", color=S.GREY, lw=0.6)
            ax[2].plot(r["design"]["R"], r["design"]["t"], "+", color=S.GREY, ms=5)
    for h, col, mk, ls in ((sca, S.GREY, "s", "--"), (lin, S.BLACK, "o", "-")):
        H = h["history"]
        ax[2].plot([e["design"]["R"] for e in H], [e["design"]["t"] for e in H], ls, color=col, lw=0.8)
        for e in H:
            ax[2].plot(e["design"]["R"], e["design"]["t"], mk, color=col, mfc=col if e.get("accepted", True) else "white")
        b = next(e for e in H if e["iter"] == h["best_iter"])
        ax[2].plot(b["design"]["R"], b["design"]["t"], "o", ms=10, mfc="none", color=S.ACCENT, mew=1.0)
    ax[2].set_xlabel(r"Head radius, $R$ (mm)")
    ax[2].set_ylabel(r"Thickness, $t$ (mm)")
    ax[2].set_xlim(R0, R1)
    ax[2].set_ylim(t0, t1)

    for a, letter in zip(ax, "abc"):
        S.panel(a, letter)
    hh = [Line2D([], [], color=S.BLACK, marker="o", mfc=S.BLACK, ls="-"),
          Line2D([], [], color=S.GREY, marker="s", mfc=S.GREY, ls="--"),
          Line2D([], [], color=S.GREY, marker="+", ls="none", ms=5),
          Line2D([], [], color=S.BLACK, marker="o", mfc="white", ls="none"),
          Line2D([], [], color=S.ACCENT, marker="o", mfc="none", ms=8, ls="none"),
          Patch(color=S.LIGHT, lw=0)]
    ll = ["First-order correction", "Scalar correction", "Finite-difference run", "Rejected step", "Final design",
          "Accepted margin band"]
    fig.legend(hh, ll, loc="upper center", ncol=6, bbox_to_anchor=(0.5, 1.0), handlelength=1.8, columnspacing=1.2)
    fig.tight_layout(w_pad=1.4, rect=(0, 0, 1, 0.88))
    out = os.path.join(IMG, "loop_convergence.png")
    fig.savefig(out)
    plt.close(fig)
    return out


def _trim(img, pad=12):
    """Crop the white margin of an Abaqus screenshot."""
    mask = (img[..., :3] < 0.97).any(axis=2)
    ys, xs = np.where(mask)
    return img[max(ys.min() - pad, 0):ys.max() + pad, max(xs.min() - pad, 0):xs.max() + pad]


def fig_contours():
    h = _load("linear")
    H = h["history"]
    first, best = H[0], next(e for e in H if e["iter"] == h["best_iter"])
    files = [os.path.join(CONT, f"it{e['iter']}.png") for e in (first, best)]
    if not all(os.path.exists(f) for f in files):
        return None
    ims = [_trim(plt.imread(f)) for f in files]
    fig, ax = plt.subplots(1, 2, figsize=(S.DOUBLE, 3.1))
    for a, im, letter, e in zip(ax, ims, "ab", (first, best)):
        a.imshow(im, interpolation="lanczos")
        a.set_axis_off()
        a.text(0.0, 1.0, f"({letter})", transform=a.transAxes, ha="left", va="bottom", fontsize=10)
        d = e["design"]
        a.text(0.5, -0.03, f"$R$ = {d['R']:.2f} mm, $t$ = {d['t']:.2f} mm;  peak $\\sigma_\\mathrm{{vM}}$ = "
               f"{e['fea']['peak_mises']:.1f} MPa;  MS = ${e['ms_fea_min']:+.3f}$",
               transform=a.transAxes, ha="center", va="top", fontsize=8)
    fig.tight_layout(w_pad=1.0)
    out = os.path.join(IMG, "lug_contours.png")
    fig.savefig(out)
    plt.close(fig)
    return out


def fig_diagram():
    """Flowchart of the loop, black and white, same fonts as the other figures."""
    from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle

    fig, ax = plt.subplots(figsize=(S.DOUBLE, 3.3))
    ax.set_xlim(0, 100)
    ax.set_ylim(-10, 39)
    ax.set_axis_off()
    W, H = 20.5, 12.5

    def box(x, y, title, detail):
        ax.add_patch(Rectangle((x - W / 2, y - H / 2), W, H, fc="white", ec=S.BLACK, lw=0.8))
        ax.text(x, y + 3.7, title, ha="center", va="center", fontsize=8.5)
        ax.text(x, y - 1.6, detail, ha="center", va="center", fontsize=7, linespacing=1.25)

    def arrow(p, q, label=None, at=None, ha="center", va="bottom"):
        ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=8, lw=0.8, color=S.BLACK,
                                     shrinkA=0, shrinkB=0))
        if label:
            ax.text(*(at or ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2 + 0.8)), label, ha=ha, va=va, fontsize=7)

    yt, yb = 31.0, 12.0
    xs = [11.5, 37.0, 62.5, 88.0]
    box(xs[0], yt, "Problem definition", "loads, material, FoS\nvariables, bounds\nobjective")
    box(xs[1], yt, "Optimisation", r"min $m(\mathbf{x})$" + "\n" + r"hand calc $\times\,c(\mathbf{x})$" + "\nSciPy SLSQP")
    box(xs[2], yt, "Parametric CAD", "Autodesk Inventor (COM)\nset parameters\nexport STEP")
    box(xs[3], yt, "FEA", "Abaqus/CAE, C3D10\n" + r"$\sigma_\mathrm{peak}$, $\Sigma RF$" + "\nbounding box")
    box(xs[1], yb, "Correction", r"$c = \sigma_\mathrm{FEA}\,/\,\sigma_\mathrm{hand}$" + "\n" + r"$\nabla c$ by finite" + "\ndifferences")
    box(xs[3], -2.5, "Final check", "mesh at half\nelement size\nreport")

    for i in range(3):
        arrow((xs[i] + W / 2, yt), (xs[i + 1] - W / 2, yt))
    ax.text((xs[1] + xs[2]) / 2, yt + 0.9, r"$\mathbf{x}_k$", ha="center", va="bottom", fontsize=7.5)
    ax.text((xs[2] + xs[3]) / 2, yt + 0.9, ".stp", ha="center", va="bottom", fontsize=7.5)

    # decision
    dx, dy, hw, hh = xs[2], yb, 9.5, 6.0
    ax.add_patch(Polygon([(dx - hw, dy), (dx, dy + hh), (dx + hw, dy), (dx, dy - hh)], closed=True,
                         fc="white", ec=S.BLACK, lw=0.8))
    ax.text(dx, dy + 0.9, r"$0 \leq \mathrm{MS}_\mathrm{FEA} \leq 0.03$", ha="center", va="center", fontsize=7)
    ax.text(dx, dy - 1.6, "and converged?", ha="center", va="center", fontsize=7)
    # FEA -> decision: down from FEA, left into the diamond's right corner
    ax.plot([xs[3], xs[3]], [yt - H / 2, dy], color=S.BLACK, lw=0.8)
    arrow((xs[3], dy), (dx + hw, dy))
    ax.text(xs[3] + 1.0, (yt - H / 2 + dy) / 2, r"$\mathrm{MS}_\mathrm{FEA}$", ha="left", va="center", fontsize=7.5)
    arrow((dx - hw, dy), (xs[1] + W / 2, yb), "no")
    ax.plot([dx, dx], [dy - hh, -2.5], color=S.BLACK, lw=0.8)
    arrow((dx, -2.5), (xs[3] - W / 2, -2.5))
    ax.text(dx + 1.0, dy - hh - 1.6, "yes", ha="left", va="center", fontsize=7)
    arrow((xs[1], yb + H / 2), (xs[1], yt - H / 2))
    ax.text(xs[1] + 1.0, (yb + yt) / 2, "corrected\nhand calc", ha="left", va="center", fontsize=7)

    out = os.path.join(IMG, "loop.png")
    fig.savefig(out)
    plt.close(fig)
    return out


if __name__ == "__main__":
    os.makedirs(IMG, exist_ok=True)
    for f in (fig_diagram, fig_validation, fig_loop, fig_contours):
        try:
            print(f.__name__, "->", f())
        except FileNotFoundError as e:
            print(f.__name__, "skipped, missing", e.filename)
