"""Generate the GPU Monitor app icon (multi-size .ico).

Draws a green GPU/chip glyph with dark slots and a small fan, matching the
widget's tray icon. Writes to assets/gpu-monitor.ico and C:\\icons\\gpu-monitor.ico.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

GREEN = (63, 185, 80, 255)
DARK = (19, 21, 26, 255)
DIM = (40, 46, 56, 255)


def render(size: int) -> Image.Image:
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = round(s * 0.10)
    # dark rounded backing
    d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=round(s * 0.18), fill=DARK)
    # green chip body
    m = round(s * 0.22)
    d.rounded_rectangle([m, m, s - m, s - m], radius=round(s * 0.07), fill=GREEN)
    # dark slots (like RAM/heatsink fins)
    slot_top = round(s * 0.30)
    slot_bot = round(s * 0.62)
    xs = [0.32, 0.45, 0.58]
    w = max(1, round(s * 0.05))
    for fx in xs:
        x = round(s * fx)
        d.rectangle([x, slot_top, x + w, slot_bot], fill=DARK)
    # fan circle
    cx, cy, r = round(s * 0.70), round(s * 0.68), round(s * 0.11)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=DARK)
    d.ellipse(
        [cx - r // 3, cy - r // 3, cx + r // 3, cy + r // 3], fill=GREEN
    )
    return img


def main() -> None:
    sizes = [16, 24, 32, 48, 64, 128, 256]
    imgs = [render(s) for s in sizes]
    here = Path(__file__).resolve().parent
    targets = [here / "gpu-monitor.ico", Path(r"C:\icons\gpu-monitor.ico")]
    for t in targets:
        try:
            t.parent.mkdir(parents=True, exist_ok=True)
            imgs[0].save(t, format="ICO", sizes=[(s, s) for s in sizes], append_images=imgs[1:])
            print("wrote", t)
        except OSError as e:
            print("skip", t, e)


if __name__ == "__main__":
    main()
