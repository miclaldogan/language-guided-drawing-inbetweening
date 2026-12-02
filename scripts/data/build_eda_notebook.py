"""Write and run the pilot EDA notebook: python scripts/data/build_eda_notebook.py

Runs the cells in this interpreter and stores their real output, so no Jupyter is needed.
Numbers and charts only: no frame of the recordings goes into the repository.
"""

import base64
import contextlib
import io
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from language_guided_drawing_inbetweening.data.catalog import REPO_ROOT

CELLS = [
    ("m", "# Pilot verisi: keşifsel analiz\n\nBir katılımcının 2 Aralık 2026'da çektiği kliplerin, çizim hattından geçen kısmı. Sayılar `data/processed/pilot/cNN/stats.json` ve `pose.jsonl` dosyalarından hesaplanır. Görüntüler depoda yoktur."),
    ("c", """import json
import matplotlib.pyplot as plt
import numpy as np
from language_guided_drawing_inbetweening.data.catalog import REPO_ROOT
from language_guided_drawing_inbetweening.preprocessing.landmarks import load_observations

root = REPO_ROOT / "data/processed/pilot"
stats = {p.parent.name: json.loads(p.read_text()) for p in sorted(root.glob("c??/stats.json"))}
split = json.loads((REPO_ROOT / "docs/dataset/PILOT_SPLIT.json").read_text())["split"]
INK, PINK, GREY = "#15111a", "#d8296c", "#b9b3bd"
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 110, "font.size": 10})
names = list(stats)
print(len(names), "klip,", sum(s["frames"] for s in stats.values()), "kare (15 fps),",
      round(sum(s["duration_s"] for s in stats.values())), "saniye")"""),
    ("m", "## Süre ve çözünürlük"),
    ("c", """d = np.array([s["duration_s"] for s in stats.values()])
print(f"süre: ortanca {np.median(d):.1f} s, en kısa {d.min():.1f}, en uzun {d.max():.1f}")
print("çözünürlük:", sorted({tuple(s["source_size"]) for s in stats.values()}))
print("kaynak fps:", sorted({round(s["source_fps"]) for s in stats.values()}))
fig, ax = plt.subplots(figsize=(8, 2.8))
ax.bar(names, d, color=INK)
ax.set_ylabel("saniye"); ax.set_title("Klip süreleri", loc="left"); ax.tick_params(axis="x", rotation=60)
plt.show()"""),
    ("m", "## Hangi eklemler görünüyor?\n\nSenaryolar yandan tüm vücut olarak yazılmıştı. Ayak bileklerinin görünme oranı, çekimlerin bunu karşılayıp karşılamadığını gösterir."),
    ("c", """for part in ("wrists", "hips", "ankles"):
    v = [s["visible"][part] for s in stats.values()]
    print(f"{part:7s} ortalama {np.mean(v):.2f}, en düşük {min(v):.2f}")
print("poz bulunan kare: %", round(100 * sum(s["pose_found"] for s in stats.values()) / sum(s["frames"] for s in stats.values()), 1))
fig, ax = plt.subplots(figsize=(8, 3))
for part, colour, mark in (("wrists", INK, "o"), ("hips", GREY, "s"), ("ankles", PINK, "^")):
    ax.plot(names, [s["visible"][part] for s in stats.values()], mark, color=colour, label=part)
ax.set_ylim(-0.03, 1.05); ax.set_ylabel("görünen kare oranı"); ax.set_title("Görünürlük", loc="left")
ax.tick_params(axis="x", rotation=60); ax.legend(frameon=False, ncols=3, loc="upper right", bbox_to_anchor=(1, 1.2))
plt.show()"""),
    ("m", "## Hareket miktarı\n\nHer eklemin klip içindeki yer değiştirme genliği (kadraj yüksekliğine oranla, %5–%95 aralığı). Kamera elde tutulduğu için kamera hareketi de içindedir."),
    ("c", """def swing(clip, joints):
    obs = [o.pose for o in load_observations(root / clip / "pose.jsonl") if o.pose]
    best = []
    for j in joints:
        xy = np.array([o[j][:2] for o in obs if o[j][2] >= 0.5])
        if len(xy) > 10:
            best.append(np.hypot(*(np.percentile(xy, 95, axis=0) - np.percentile(xy, 5, axis=0))))
    return max(best) if best else np.nan
wrist = np.array([swing(c, ("left_wrist", "right_wrist")) for c in names])
head = np.array([swing(c, ("nose",)) for c in names])
print("ortanca genlik: bilek", round(float(np.nanmedian(wrist)), 2), " baş", round(float(np.nanmedian(head)), 2))
fig, ax = plt.subplots(figsize=(8, 2.8))
x = np.arange(len(names))
ax.bar(x - 0.2, wrist, 0.38, color=INK, label="bilek"); ax.bar(x + 0.2, head, 0.38, color=PINK, label="baş")
ax.set_xticks(x, names, rotation=60); ax.set_ylabel("kadraj yüksekliği"); ax.set_title("Hareket genliği", loc="left"); ax.legend(frameon=False, ncols=2)
plt.show()"""),
    ("m", "## Çizgi titremesi\n\nAynı çizimlerin optik akışla sabitlenmeden önceki ve sonraki titreme skoru (düşük daha iyi)."),
    ("c", """raw = np.array([s["flicker_raw"] for s in stats.values()]); st = np.array([s["flicker_stabilized"] for s in stats.values()])
print(f"ortalama {raw.mean():.5f} -> {st.mean():.5f} (%{100 * (1 - st.mean() / raw.mean()):.0f} azalma), azalan klip: {(st < raw).sum()}/{len(raw)}")
fig, ax = plt.subplots(figsize=(8, 2.8))
ax.vlines(x, st, raw, color=GREY); ax.plot(x, raw, "o", color=INK, label="ham"); ax.plot(x, st, "o", color=PINK, label="sabitlenmiş")
ax.set_xticks(x, names, rotation=60); ax.set_ylim(0); ax.set_title("Titreme", loc="left"); ax.legend(frameon=False, ncols=2)
plt.show()"""),
    ("m", "## Ayrılan test seti\n\nKlipler içerik özetine göre sıralanıp bölündü (`docs/dataset/PILOT_SPLIT.json`). c10, çizim üslubu onun üzerinde ayarlandığı için teste giremez."),
    ("c", """for part, clips in split.items():
    print(f"{part:12s} {len(clips):2d} klip, {sum(stats[c]['frames'] for c in clips):4d} kare: {', '.join(clips)}")"""),
    ("m", "## Sınırlar\n\n- Tek katılımcı: test klipleri görülmemiş kayıtlardır, görülmemiş kişiler değildir.\n- Klipler senaryo kataloğuyla eşlenip etiketlenmedi; hareket sırası bu veride henüz ölçülemez.\n- Çekilen 23 klibin bir kısmı henüz işlenmedi; buradaki sayılar yalnızca işlenenlerindir."),
]  # fmt: skip

scope: dict = {}
cells = []
for kind, source in CELLS:
    lines = source.splitlines(keepends=True)
    n = f"cell-{len(cells):02d}"
    if kind == "m":
        cells.append({"cell_type": "markdown", "id": n, "metadata": {}, "source": lines})
        continue
    out = io.StringIO()
    images: list[str] = []

    def show(images=images):
        buffer = io.BytesIO()
        plt.savefig(buffer, format="png", bbox_inches="tight")
        plt.close()
        images.append(base64.b64encode(buffer.getvalue()).decode())

    plt.show = show
    with contextlib.redirect_stdout(out):
        exec(source, scope)
    outputs = [{"output_type": "stream", "name": "stdout", "text": out.getvalue().splitlines(True)}]
    outputs += [
        {"output_type": "display_data", "metadata": {}, "data": {"image/png": i}} for i in images
    ]
    print(out.getvalue(), end="")
    cells.append(
        {
            "cell_type": "code",
            "id": n,
            "metadata": {},
            "source": lines,
            "outputs": outputs,
            "execution_count": sum(c["cell_type"] == "code" for c in cells) + 1,
        }  # fmt: skip
    )
kernel = {"display_name": "Python 3", "language": "python", "name": "python3"}
book = {"cells": cells, "metadata": {"kernelspec": kernel}, "nbformat": 4, "nbformat_minor": 5}
path = REPO_ROOT / "notebooks/01-data-exploration/pilot_eda.ipynb"
path.write_text(json.dumps(book, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
