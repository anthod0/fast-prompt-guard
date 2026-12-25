"""Render the Pareto chart with Red Hat Text installed."""

# /// script
# dependencies = ["pillow==13.0.0", "fonttools", "numpy", "scikit-learn"]
# ///
from math import ceil, hypot, log, log10

import numpy as np
from chart_drawing import Chart, S
from metrics import comparison, load
from PIL import ImageFont

d = Chart(1200, "Macro ROC-AUC by median CPU latency and model size")
ink, mut, blue, grid = "#111932", "#303C53", "#3042CF", "#DFE3EB"
boxes = []


def t(x, y, s, z, c=ink, a="lm"):
    f = ImageFont.truetype("RedHatText-Bold.otf", round(z * S))
    xy = (x * S, y * S)
    left, u, r, b = d.textbbox(xy, s, font=f, anchor=a, stroke_width=3 * S)
    assert 0 < left < r < d.image.width and 0 < u < b < d.image.height, s
    for L, U, R, B, name in boxes:
        assert left >= R or L >= r or u >= B or U >= b, (name, s)
    boxes.append((left, u, r, b, s))
    d.label(xy, s, f, c, a, 3 * S)


def line(x, y, X, Y, c=grid, w=1, step=0):
    n = hypot(X - x, Y - y)
    for i in range(0, ceil(n), step or ceil(n)):
        j = min(n, i + step * 0.59) if step else n
        d.line(
            tuple(
                round(a * S)
                for a in (
                    x + (X - x) * i / n,
                    y + (Y - y) * i / n,
                    x + (X - x) * j / n,
                    y + (Y - y) * j / n,
                )
            ),
            c,
            round(w * S),
        )


def dot(x, y, r, c):
    d.ellipse(tuple(round(a * S) for a in (x - r, y - r, x + r, y + r)), fill=c)


def X(ms):
    return 154 + 1340 * log10(ms * 10) / log10(5000)


def Y(v):
    return 160 + (1 - v) * 3480


for i in range(75, 101, 5):
    y = Y(i / 100)
    line(154, y, 1494, y, grid, 2, 14)
    t(128, y, f"{i / 100:.2f}", 40, mut, "rm")
for ms in [0.1, 1, 10, 100, 500]:
    x = X(ms)
    line(x, 160, x, 1030, grid, 2, 14)
    t(x, 1082, f"{ms} ms", 40, mut, "mm")
t(42, 64, "Macro ROC-AUC", 58)
line(584, 64, 676, 64, blue, 5, 25)
t(694, 64, "Pareto frontier", 39)
for i in range(3):
    dot(1028 + i * 36, 64, 7 + i * 5, mut)
t(1136, 64, "Model size (log scale)", 39)
line(148, 1152, 88, 1152, blue, 5)
for v in [-14, 14]:
    line(88, 1152, 106, 1152 + v, blue, 5)
t(170, 1152, "Faster", 44, blue)
t(890, 1152, "CPU p50 latency per request (log scale)", 46, ink, "mm")
labels = {
    "fast-prompt-guard": (205, 326, "lm", blue),
    "Wolf-Defender": (1550, 384, "rm", "#abb3c1"),
    "Horizon-small": (954, 208, "rm", "#717B8D"),
    "PIGuard": (1226, 786, "rm", "#cbd0d9"),
    "Meta PG2-86M": (1264, 924, "rm", "#9ea6b5"),
    "Sentinel v2": (1526, 588, "rm", "#abb3c1"),
}
models, _ = load()
results = comparison(models)
auc = results["prompt-guard-base"][:, 0].mean()
base_ms = np.median(models["prompt-guard-base"]["times"])
pts = {"fast-prompt-guard": ("1.15 MB", f"{base_ms:.3f}", auc)}
for key, name in zip(
    ["wolf-defender", "horizon-small", "piguard", "pg2-86m", "sentinel-v2"],
    list(labels)[1:],
    strict=True,
):
    model = models[key]
    size = model["data"]["bytes"] / 1e6
    pts[name] = (
        f"{size:.1f} MB",
        f"{np.median(model['times']):.3f}",
        results[key][:, 0].mean(),
    )
coords = {name: (X(float(ms)), Y(score)) for name, (_, ms, score) in pts.items()}
line(*coords["fast-prompt-guard"], *coords["Horizon-small"], blue, 5, 26)
for name, (size, ms, score) in pts.items():
    x, y = coords[name]
    tx, ty, anchor, fill = labels[name]
    hi = fill == blue
    c = blue if hi else mut
    r = 15 + 15 * log(float(size.split()[-2]) / 1.5) / log(1192.1 / 1.5)
    if hi:
        line(x, y, x, 412, c, 3)
    if name == "Sentinel v2":
        line(x, y, x, 680, mut, 3)
    dot(x, y, r + 3, "white")
    dot(x, y, r, c)
    dot(x, y, r - 3, fill)
    dot(x, y, 7, "white")
    t(tx, ty, f"{name}  {score:.4f}", 44, c if hi else ink, anchor)
    t(tx, ty + 51, size + " · " + ms + " ms", 39, c, anchor)
d.save("pareto")
