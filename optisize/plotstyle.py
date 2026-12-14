"""One plotting style for every figure in the repo: plain, journal-like, readable in print.

Rules: serif text with STIX maths, ticks inward on all four sides, minor ticks, no chart titles
(the caption says what a panel shows), panel letters (a), (b), units in brackets on every axis,
black and grey for data with one accent colour, thin lines, 300 dpi.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

BLACK = "#000000"
GREY = "#7f7f7f"
LIGHT = "#d9d9d9"
ACCENT = "#b2182b"      # one colour for "the result that matters"

SINGLE = 3.5            # in, one journal column
DOUBLE = 7.2            # in, full width

RC = {
    "font.family": "serif",
    "font.serif": ["STIXGeneral", "Times New Roman", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": 9,
    "axes.labelsize": 9,
    "axes.titlesize": 9,
    "legend.fontsize": 8,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "axes.linewidth": 0.6,
    "axes.spines.top": True,
    "axes.spines.right": True,
    "xtick.direction": "in",
    "ytick.direction": "in",
    "xtick.top": True,
    "ytick.right": True,
    "xtick.minor.visible": True,
    "ytick.minor.visible": True,
    "xtick.major.size": 3.5,
    "ytick.major.size": 3.5,
    "xtick.minor.size": 2.0,
    "ytick.minor.size": 2.0,
    "xtick.major.width": 0.6,
    "ytick.major.width": 0.6,
    "xtick.minor.width": 0.5,
    "ytick.minor.width": 0.5,
    "lines.linewidth": 1.0,
    "lines.markersize": 4.5,
    "legend.frameon": False,
    "legend.handlelength": 2.0,
    "axes.grid": False,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.03,
    "figure.dpi": 100,
}


def apply():
    plt.rcParams.update(RC)


def panel(ax, letter):
    """Panel letter (a), (b), ... just above the top-left corner of the axes frame (never hits a y label)."""
    ax.text(0.0, 1.03, f"({letter})", transform=ax.transAxes, ha="left", va="bottom", fontsize=10)


def integer_xticks(ax, values):
    ax.set_xticks(list(values))
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())


def plain_y(ax, min_span=None):
    """No offset / scientific notation on y; if the data hardly vary, show at least `min_span` around them."""
    ax.yaxis.set_major_formatter(matplotlib.ticker.ScalarFormatter(useOffset=False))
    if min_span:
        lo, hi = ax.get_ylim()
        if hi - lo < min_span:
            c = 0.5 * (lo + hi)
            ax.set_ylim(c - min_span / 2, c + min_span / 2)


def log_xticks(ax, values):
    """Labelled ticks at chosen values on a log axis, written as 2×10^4 etc. (for spans of about one decade)."""
    def fmt(x, _):
        e = int(np.floor(np.log10(x)))
        m = x / 10 ** e
        return rf"$10^{{{e}}}$" if abs(m - 1) < 1e-9 else rf"${m:g}\times10^{{{e}}}$"
    ax.xaxis.set_major_locator(matplotlib.ticker.FixedLocator(values))
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(fmt))
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
