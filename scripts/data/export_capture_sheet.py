"""Build the sheet handed to participants: every scene, both versions, drawn pose by pose.

python scripts/data/export_capture_sheet.py                 # writes the PDF under docs/dataset/
python scripts/data/export_capture_sheet.py --html out.html # keep the intermediate HTML too

Everything on the sheet comes from the scenario catalog; the figures are drawn from the same
puppet skeleton the pipeline tests use. Printing needs Google Chrome or Chromium.
"""

from __future__ import annotations

import argparse
import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from language_guided_drawing_inbetweening.data import Catalog, load_catalog
from language_guided_drawing_inbetweening.data.catalog import REPO_ROOT, Pair, Variant
from language_guided_drawing_inbetweening.plan import ACTIONS
from language_guided_drawing_inbetweening.preprocessing import synthetic as stage

OUTPUT = REPO_ROOT / "docs" / "dataset" / "Cue_Cekim_Senaryolari_v1.pdf"
BROWSERS = ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser")

# Part of the stage shown in each small panel, in metres.
VIEW_X0, VIEW_X1, VIEW_TOP = 0.75, 3.75, 2.75
MARKS = {"MB": stage.M0 - stage.STEP_BACK, "M0": stage.M0, "M1": stage.M0 + stage.HOP,
         "M2": stage.M0 + stage.WALK}  # fmt: skip
TARGET_HEIGHT = 2.2

CSS = """
@page { size: A4; margin: 14mm 14mm 15mm; }
* { box-sizing: border-box; }
body { font: 9.6pt/1.42 "Inter", "Noto Sans", "DejaVu Sans", Arial, sans-serif; color: #1c1b22;
       margin: 0; }
.kicker { font-size: 7.4pt; letter-spacing: .28em; text-transform: uppercase; color: #7a2e3a; }
h1 { font-size: 25pt; line-height: 1.1; margin: 5pt 0 7pt; letter-spacing: -.01em; }
h2 { font-size: 11.5pt; margin: 13pt 0 4pt; }
p { margin: 0 0 5pt; }
.lead { font-size: 10.6pt; max-width: 150mm; }
.stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 7pt; margin: 10pt 0 2pt; }
.stat { border-top: 1.6pt solid #1c1b22; padding-top: 4pt; font-size: 8.2pt; color: #55535f; }
.stat b { display: block; font-size: 17pt; line-height: 1.1; color: #1c1b22; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 12pt; }
table { border-collapse: collapse; width: 100%; font-size: 8.8pt; }
td { padding: 2.4pt 0; vertical-align: top; border-top: .5pt solid #d9d6dd; }
td.id { font-weight: 700; width: 28pt; }
ul { margin: 0; padding-left: 12pt; }
li { margin-bottom: 2pt; }
.beats { display: grid; grid-template-columns: 1fr 2.2fr 1fr 1.6fr; gap: 3pt; margin: 4pt 0; }
.beats div { background: #f1eef3; padding: 4pt 5pt; font-size: 8.2pt; }
.beats b { display: block; font-size: 9.2pt; }
.scene { break-inside: avoid; border-top: 1.6pt solid #1c1b22; margin-top: 11pt; padding-top: 5pt; }
.scene header { display: flex; align-items: baseline; gap: 7pt; }
.num { font-size: 17pt; font-weight: 700; color: #7a2e3a; }
.scene h3 { font-size: 13pt; margin: 0; }
.tag { font-size: 7pt; letter-spacing: .12em; text-transform: uppercase; border: .7pt solid #7a2e3a;
       color: #7a2e3a; padding: 1pt 4pt; }
.story { color: #55535f; font-size: 8.8pt; margin: 2pt 0 2pt; }
.end { font-size: 8.4pt; margin-bottom: 4pt; }
.end b { font-size: 7pt; letter-spacing: .12em; text-transform: uppercase; color: #7a2e3a;
         margin-right: 4pt; }
.variant { border: .6pt solid #d9d6dd; padding: 5pt 6pt 4pt; }
.variant .head { display: flex; align-items: baseline; gap: 6pt; margin-bottom: 2pt; }
.letter { font-size: 13pt; font-weight: 700; }
.code { font-size: 7.6pt; color: #55535f; letter-spacing: .06em; }
.order { font-size: 8.2pt; font-weight: 600; margin-left: auto; }
.strip { display: flex; align-items: flex-end; gap: 1pt; margin: 2pt 0 3pt; }
.strip svg { flex: 1; min-width: 0; height: auto; }
.strip .arrow { font-size: 10pt; color: #a7a3ad; padding-bottom: 14pt; }
ol { margin: 0; padding-left: 13pt; font-size: 8.8pt; }
.page-break { break-before: page; }
.foot { margin-top: 9pt; font-size: 7.6pt; color: #7d7a86; }
"""


def _figure(progress: dict[str, float], caption: str, box: bool, final: bool) -> str:
    """One key pose as an SVG panel."""
    joints = stage.skeleton(progress)
    scale = 40.0  # SVG units per metre
    width, height = (VIEW_X1 - VIEW_X0) * scale, VIEW_TOP * scale + 13
    px = lambda p: f"{(p[0] - VIEW_X0) * scale:.1f},{(VIEW_TOP - p[1]) * scale:.1f}"  # noqa: E731
    ink = "#1c1b22" if final else "#6d6a76"
    parts = [
        f'<svg viewBox="0 0 {width:.0f} {height:.0f}" xmlns="http://www.w3.org/2000/svg">',
        f'<line x1="0" x2="{width:.0f}" y1="{(VIEW_TOP - stage.FLOOR) * scale:.1f}"'
        f' y2="{(VIEW_TOP - stage.FLOOR) * scale:.1f}" stroke="#b9b5c0" stroke-width="1"/>',
    ]
    floor_y = (VIEW_TOP - stage.FLOOR) * scale
    for name, x in MARKS.items():
        sx = (x - VIEW_X0) * scale
        parts.append(f'<line x1="{sx:.1f}" x2="{sx:.1f}" y1="{floor_y:.1f}" y2="{floor_y + 3:.1f}"'
                     ' stroke="#7a2e3a" stroke-width="1"/>')  # fmt: skip
        parts.append(f'<text x="{sx:.1f}" y="{floor_y + 10:.1f}" font-size="5.6" fill="#7a2e3a"'
                     f' text-anchor="middle">{name}</text>')  # fmt: skip
    target_y = (VIEW_TOP - stage.FLOOR - TARGET_HEIGHT) * scale
    parts.append(f'<circle cx="{width - 4:.1f}" cy="{target_y:.1f}" r="2" fill="#7a2e3a"/>')
    parts.append(f'<text x="{width - 9:.1f}" y="{target_y + 2:.1f}" font-size="5.6" fill="#7a2e3a"'
                 ' text-anchor="end">T</text>')  # fmt: skip
    if box:
        x0, y0 = MARKS["M1"] - 0.25, stage.FLOOR + stage.BOX_HEIGHT
        parts.append(f'<rect x="{(x0 - VIEW_X0) * scale:.1f}" y="{(VIEW_TOP - y0) * scale:.1f}"'
                     f' width="{0.5 * scale:.1f}" height="{stage.BOX_HEIGHT * scale:.1f}"'
                     ' fill="#d9d6dd"/>')  # fmt: skip

    def line(a, b, w=2.6):
        parts.append(f'<polyline points="{px(a)} {px(b)}" stroke="{ink}" stroke-width="{w}"'
                     ' stroke-linecap="round" fill="none"/>')  # fmt: skip

    hip, shoulder, head = joints["hip"], joints["shoulder"], joints["head"]
    for side in ("left_ankle", "right_ankle"):
        ankle = joints[side]
        knee = stage._knee(hip, ankle)
        line(hip, knee)
        line(knee, ankle)
        line(ankle, (ankle[0] + 0.15, ankle[1]))
    line(hip, shoulder)
    line(shoulder, head)
    for side in ("left_wrist", "right_wrist"):
        line(shoulder, joints[side], 2.2)
    cx, cy = px(head).split(",")
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{stage.HEAD_RADIUS * scale:.1f}" fill="#fff"'
                 f' stroke="{ink}" stroke-width="1.8"/>')  # fmt: skip
    line(head, joints["nose"], 1.8)
    parts.append(f'<text x="{width / 2:.1f}" y="{height - 0.5:.1f}" font-size="6.2"'
                 f' fill="#55535f" text-anchor="middle">{html.escape(caption)}</text>')  # fmt: skip
    parts.append("</svg>")
    return "".join(parts)


def _strip(variant: Variant) -> str:
    """Neutral pose, then the pose after each action."""
    box = "step_up" in variant.order
    panels, state = [], {}
    panels.append(_figure(dict(state), "başlangıç", box, final=False))
    for position, action in enumerate(variant.order, start=1):
        state[action] = 1.0
        last = position == len(variant.order)
        caption = f"{position}. {ACTIONS[action].label_tr}"
        panels.append(_figure(dict(state), caption, box, final=last))
    return '<span class="arrow">›</span>'.join(panels)


def _steps(direction: str) -> str:
    steps = [part.strip() for part in re.split(r"\s*\d\)\s*", direction) if part.strip()]
    return "<ol>" + "".join(f"<li>{html.escape(step)}</li>" for step in steps) + "</ol>"


def _variant(variant: Variant) -> str:
    letter = variant.id[-1]
    order = " → ".join(ACTIONS[action].label_tr for action in variant.order)
    return (
        f'<div class="variant"><div class="head"><span class="letter">{letter}</span>'
        f'<span class="code">{variant.id}</span><span class="order">{html.escape(order)}</span>'
        f'</div><div class="strip">{_strip(variant)}</div>{_steps(variant.direction_tr)}</div>'
    )


def _scene(number: int, pair: Pair) -> str:
    tag = '<span class="tag">basamak gerekir</span>' if "step_up" in pair.variants[0].order else ""
    return (
        f'<section class="scene"><header><span class="num">{number:02d}</span>'
        f"<h3>{html.escape(pair.title.tr)}</h3>{tag}</header>"
        f'<p class="story">{html.escape(pair.story_tr)}</p>'
        f'<p class="end"><b>Bitiş pozu</b>{html.escape(pair.end_state.tr)}</p>'
        f'<div class="two">{_variant(pair.variants[0])}{_variant(pair.variants[1])}</div>'
        "</section>"
    )


def render_html(catalog: Catalog) -> str:
    design, rec = catalog.design, catalog.recording
    beat = f"{60.0 / rec.tempo_bpm:.1f}".replace(".", ",")
    marks = "".join(
        f'<tr><td class="id">{t.id}</td><td>{html.escape(t.tr)}</td></tr>' for t in rec.targets
    )
    scenes = "".join(_scene(i, pair) for i, pair in enumerate(catalog.pairs, start=1))
    return f"""<!doctype html><html lang="tr"><head><meta charset="utf-8">
<title>Cue · Çekim Senaryoları</title><style>{CSS}</style></head><body>
<div class="kicker">Cue · Veri seti çekimi · Senaryo kataloğu v{catalog.version}</div>
<h1>Çekim Senaryoları</h1>
<p class="lead">Çekimde oynayacağınız {len(catalog.variants)} kısa sahne. Sahneler çiftler
hâlindedir: bir çiftin A ve B sürümü aynı pozdan başlar, aynı pozda biter; yalnızca hareketlerin
sırası değişir. Sıra değişince anlatılan hikâye de değişir. Bizim için önemli olan tam olarak bu
sıradır.</p>
<div class="stats">
<div class="stat"><b>{len(catalog.variants)}</b>sahne ({len(catalog.pairs)} çift × A/B)</div>
<div class="stat"><b>{design.takes_per_scenario}</b>çekim, her sahne için</div>
<div class="stat"><b>10–12 sn</b>bir klibin süresi</div>
<div class="stat"><b>{design.reps_per_take} kez</b>sahne, her klipte</div>
</div>
<div class="two">
<div><h2>Başlangıç pozu</h2><p>{html.escape(catalog.neutral_pose.tr)}</p>
<h2>Yön</h2><p>Kameraya yan durursunuz. <b>İleri</b>, yüzünüzün baktığı yöndür; <b>geri</b>
arkanızdır. Sol ve sağı düşünmenize gerek yok. Çekim boyunca kameraya dönmeyin.</p>
</div>
<div><h2>Yerdeki işaretler</h2><table>{marks}</table></div>
</div>
<h2>Tempo</h2>
<p>Metronom {rec.tempo_bpm} BPM çalar; bir vuruş {beat} saniyedir. Her hareket tam bir vuruş
sürer; <b>yürüme iki vuruştur</b>: her vuruşta bir adım, ikincisinde ayaklar birleşir.</p>
<div class="beats"><div><b>1 vuruş</b>nötr bekle</div>
<div><b>hareketler</b>sırayla, aralıksız</div><div><b>1 vuruş</b>bitiş pozunda dur</div>
<div><b>2 vuruş</b>M0'a ve nötr poza dön</div></div>
<p>Ardından aynı sahne bir kez daha oynanır.</p>
<div class="two">
<div><h2>Dikkat edilecekler</h2><ul>
<li>Her hareketi vuruşun tamamına yayın. Çok hızlı yapılan hareket kayıtta görünmez.</li>
<li>Sıçramada çök, sıçra, in ve dengeni bul; hepsi bir vuruşa sığsın.</li>
<li>Bir hareket bitmeden sonrakine başlamayın; arada beklemeyin.</li>
<li>Bitiş pozunu tam bir vuruş boyunca tutun.</li>
<li>İşaretlere tam basın; M2'yi geçmeyin, kadrajdan çıkmayın.</li>
<li>Konuşmayın, gülmeyin, çekimi yapan kişiye bakmayın.</li>
<li>Çiftin öbür sırasını oynarsanız çekim tekrarlanır; sorun değil.</li>
<li>Her sahneden önce bir prova yapılır, sonra {design.takes_per_scenario} çekim alınır.</li>
</ul></div>
<div><h2>Güvenlik ve kıyafet</h2><ul>
<li>Sahnelerde sıçrama, derin çömelme, arkaya bakmadan geri adım ve basamağa çıkma var.
Diz, bel ya da denge sorununuz varsa önceden söyleyin; istemediğiniz sahneyi oynamazsınız.</li>
<li>Düz tabanlı ayakkabı ya da çıplak ayak; zemin kuru ve kaymaz olmalı.</li>
<li>Vücuda oturan, düz renkli, duvardan ayrışan kıyafet. Etek, atkı ve bol kol dizleri ve
dirsekleri gizler. Saçınızı toplayın.</li>
</ul></div></div>
<div class="page-break"></div>
<div class="kicker">Sahneler</div>
<p class="story" style="margin-top:4pt">Çizimler her hareketten sonraki pozu gösterir. A ve B'nin
ilk ve son çizimi aynıdır; fark ortadadır.</p>
{scenes}
<p class="foot">Bu sayfa configs/data/scenarios.v1.yaml dosyasından üretilmiştir
(scripts/data/export_capture_sheet.py). Katalog ders sorumlusunun onayını beklemektedir.</p>
</body></html>"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--html", type=Path, help="also write the HTML here")
    args = parser.parse_args()

    page = render_html(load_catalog())
    if args.html:
        args.html.write_text(page, encoding="utf-8")
    browser = next((path for name in BROWSERS if (path := shutil.which(name))), None)
    if browser is None:
        print("no Chrome or Chromium found; use --html and print it yourself", file=sys.stderr)
        return 0 if args.html else 1
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "sheet.html"
        source.write_text(page, encoding="utf-8")
        result = subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
             f"--user-data-dir={tmp}/profile", f"--print-to-pdf={args.output}", source.as_uri()],
            capture_output=True, text=True,
        )  # fmt: skip
    if result.returncode != 0 or not args.output.is_file():
        print(result.stderr.strip() or "printing failed", file=sys.stderr)
        return 1
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
