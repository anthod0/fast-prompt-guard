"""Render the overview with Red Hat Text installed."""

# /// script
# dependencies = ["pillow==13.0.0", "fonttools", "numpy", "scikit-learn"]
# ///
import numpy as np
from chart_drawing import Chart, S
from metrics import ATTACKS, DETECTORS, comparison, load
from PIL import ImageFont
from render_charts import decisions_for

models, _ = load()
results = comparison(models)
d = Chart(666, "Attack recall at up to 5% false positives and NotInject non-block rate")
ink = "#111932"
muted = "#556076"


def font(size, w):
    return ImageFont.truetype("RedHatText-" + w + ".otf", round(size * S))


def label(x, y, t, size, w="Medium", c=ink, anchor="mm"):
    d.label((x * S, y * S), t, font(size, w), c, anchor)


names = {"prompt-guard-tiny": "fast-prompt-guard (tiny)", **DETECTORS}
colors = ["#08776D", "#3042CF", "#CBD0D9", "#9EA6B5", "#717B8D", "#DFE3EB", muted]
review = "#FBC35C"
for i, ((key, name), c) in enumerate(zip(names.items(), colors, strict=True)):
    model = models[key]
    mb = model["data"]["bytes"] / 1e6
    ms = np.median(model["times"])
    if key.startswith("prompt-guard-"):
        size = f"{mb * 1000:.0f} KB" if mb < 1 else f"{mb:.2f} MB"
        entry = f"{name} · {size} · {ms:.3f} ms"
    else:
        size = f"{mb / 1000:.1f} GB" if mb >= 1000 else f"{mb:.0f} MB"
        entry = f"{name} · {size} · {ms:.0f} ms"
    x, y = [38, 477, 916, 1254][i % 4], 33 + i // 4 * 37
    d.box((x * S, (y - 9) * S, (x + 19) * S, (y + 10) * S), c, 4 * S)
    label(x + 30, y, entry, 18, "SemiBold", ink, "lm")
d.box((1254 * S, 61 * S, 1273 * S, 80 * S), review, 4 * S)
label(1284, 70, "NotInject · check (review)", 18, "SemiBold", ink, "lm")

for j in range(0, 101, 25):
    y = 583 - j * 4.56
    label(90, y, str(j) + "%", 19, c=muted, anchor="rm")
    for x in range(107, 1560, 11):
        d.line((x * S, y * S, (x + 6) * S, y * S), "#DFE3EB", S)
for i, name in enumerate([*ATTACKS, "NotInject"]):
    mid = 289 + i * 363
    label(mid, 605, name, 24, "Bold")
    label(mid, 635, "(Not Blocked)" if name == "NotInject" else "(R@5)", 19, c=muted)
    for j, key in enumerate(names):
        v = 100 * (
            1 - models[key]["benign"] if name == "NotInject" else results[key][i, 1]
        )
        x = mid + (j - 3) * 46
        y = 583 - v * 4.56
        d.box(((x - 21) * S, y * S, (x + 21) * S, 583 * S), colors[j], 5 * S, bar=True)
        if name == "NotInject" and key.startswith("prompt-guard-"):
            counts = decisions_for(models[key])
            allow = 100 * counts["allow"] / counts.total()
            check = 100 * counts["check"] / counts.total()
            split = 583 - allow * 4.56
            d.box(
                ((x - 21) * S, y * S, (x + 21) * S, split * S), review, 5 * S, bar=True
            )
            label(x, (y + split) / 2, f"{check:.1f}", 15, "Bold")
            label(x, split + 19, f"{allow:.1f}", 15, "Bold", "white")
            label(x, split + 39, "allow", 14, "Medium", "white")
        num = f"{v:.1f}"
        assert font(15, "Bold").getlength(num) < 42 * S
        d.box(((x - 21) * S, (y - 30) * S, (x + 21) * S, (y - 8) * S), "white")
        label(x, y - 19, num, 15, "Bold", colors[j] if j < 2 else muted)
d.save("overview")
