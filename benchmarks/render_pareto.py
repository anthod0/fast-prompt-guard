"""Render the Pareto chart with Red Hat Text and Source Code Pro installed."""

# /// script
# dependencies = ["pillow==13.0.0", "fonttools", "numpy", "scikit-learn"]
# ///
from math import ceil, hypot, log, log10

import numpy as np
from chart_drawing import Chart, S
from metrics import comparison, load
from PIL import ImageFont

d = Chart(636, "Macro ROC-AUC by median CPU latency and model size")
ink, mut, blue, grid = "#111932", "#556076", "#3042CF", "#DFE3EB"
boxes = []


def t(x, y, s, z=18, w="Medium", c=ink, a="lm", mono=False):
    f = ImageFont.truetype(
        ("SourceCodePro-" if mono else "RedHatText-") + w + ".otf", round(z * S)
    )
    xy = (x * S, y * S)
    left, u, r, b = d.textbbox(xy, s, font=f, anchor=a)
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
    return 132 + 1360 * log10(ms * 10) / log10(5000)


def Y(v):
    return 67 + (1 - v) * 1880


for i in range(75, 101, 5):
    y = Y(i / 100)
    line(132, y, 1492, y, grid, 1.2, 10)
    t(110, y, f"{i / 100:.2f}", 18, "Medium", mut, "rm", True)
for ms in [0.1, 1, 10, 100, 500]:
    x = X(ms)
    line(x, 67, x, 537, grid, 1, 10)
    t(x, 565, f"{ms} ms", 18, "Medium", mut, "mm", True)
t(64, 32, "Macro ROC-AUC", 20, "Bold")
line(1010, 32, 1070, 32, blue, 2.4, 15)
t(1082, 32, "Pareto frontier", 17, "SemiBold", mut)
for i in range(3):
    dot(1246 + i * 21, 32, 4 + i * 3, "#9EA6B5")
t(1308, 32, "Model size (log scale)", 17, "SemiBold", mut)
line(132, 603, 102, 603, blue, 2)
for v in [-7, 7]:
    line(102, 603, 111, 603 + v, blue, 2)
t(143, 603, "Faster", 20, "Bold", blue)
t(812, 603, "CPU p50 latency per request (log scale)", 21, "Bold", ink, "mm")
labels = {
    "fast-prompt-guard": (168, 210, "lm", blue),
    "Wolf-Defender": (1124, 140, "lm", "#abb3c1"),
    "Horizon-small": (1124, 75, "lm", "#717B8D"),
    "PIGuard": (1260, 367, "rm", "#cbd0d9"),
    "Meta PG2-86M": (1260, 461, "rm", "#9ea6b5"),
    "Sentinel v2": (1492, 295, "rm", "#abb3c1"),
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
line(*coords["fast-prompt-guard"], *coords["Horizon-small"], blue, 2.5, 17)
for name, (size, ms, score) in pts.items():
    x, y = coords[name]
    tx, ty, anchor, fill = labels[name]
    hi = fill == blue
    c = blue if hi else mut
    r = 13 + 13 * log(float(size.split()[-2]) / 1.5) / log(1192.1 / 1.5)
    if hi:
        line(x, y, x, 254, c, 1.5)
    if name == "Sentinel v2":
        line(x, y, x, 340, mut, 1.5)
    dot(x, y, r + 3, "white")
    dot(x, y, r, c)
    dot(x, y, r - 1.8, fill)
    dot(x, y, 4, "white")
    t(tx, ty, f"{name}   {score:.4f}", 20, "Bold", c if hi else ink, anchor)
    t(tx, ty + 27, size + " · " + ms + " ms", 16, "Medium", c, anchor, True)
d.save("pareto")
