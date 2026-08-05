"""Generate the VRAMHog app icon: a bunny-pig on a dark rounded backing.

Everything is drawn at 4x and downsampled with LANCZOS, which is how you get
clean antialiased edges out of PIL's hard-edged draw primitives.

    python assets/make_icon.py            # writes assets/vramhog.ico + docs/logo.png
    python assets/make_icon.py --preview  # also writes a big flat PNG to eyeball
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

SS = 4  # supersampling factor

BACKING = (19, 21, 26, 255)      # widget background, so it sits on any wallpaper
PINK = (247, 160, 184, 255)      # body
PINK_DARK = (226, 118, 152, 255) # snout
PINK_IN = (255, 209, 222, 255)   # inner ear
INK = (26, 20, 26, 255)          # eyes + nostrils
GREEN = (63, 185, 80, 255)       # GPU-green accent, matches the util bars


def _ear(size: int, angle: float, flip: bool) -> Image.Image:
    """One bunny ear (outer + inner), drawn upright then rotated."""
    w, h = size, int(size * 2.4)
    pad = size  # room so rotation doesn't clip the corners
    layer = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([pad, pad, pad + w, pad + h], fill=PINK)
    inset_x, inset_y = w * 0.30, h * 0.16
    d.ellipse(
        [pad + inset_x, pad + inset_y, pad + w - inset_x, pad + h - inset_y * 1.4],
        fill=PINK_IN,
    )
    return layer.rotate(-angle if flip else angle, resample=Image.BICUBIC)


def render(size: int, backing: bool = True) -> Image.Image:
    """Draw the bunny-pig at `size` px (supersampled internally)."""
    s = size * SS
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    if backing:
        pad = s * 0.045
        d.rounded_rectangle(
            [pad, pad, s - pad, s - pad], radius=s * 0.20, fill=BACKING
        )

    # --- ears (behind the head) ---
    ear_w = int(s * 0.155)
    for cx, angle, flip in ((0.375, 16, False), (0.625, 16, True)):
        ear = _ear(ear_w, angle, flip)
        img.alpha_composite(
            ear, (int(s * cx - ear.width / 2), int(s * 0.335 - ear.height / 2))
        )

    # --- head ---
    d.ellipse([s * 0.155, s * 0.375, s * 0.845, s * 0.875], fill=PINK)

    # --- snout: a pig nose is the whole joke, so make it big ---
    d.ellipse([s * 0.385, s * 0.635, s * 0.615, s * 0.795], fill=PINK_DARK)
    for nx in (0.443, 0.557):
        d.ellipse(
            [s * nx - s * 0.021, s * 0.695, s * nx + s * 0.021, s * 0.745], fill=INK
        )

    # --- eyes ---
    er = s * 0.048
    for ex in (0.345, 0.655):
        d.ellipse([s * ex - er, s * 0.545 - er, s * ex + er, s * 0.545 + er], fill=INK)

    # --- power LED in the corner: this is a GPU tool, after all. Kept off the
    # face on purpose -- on the cheek it just reads as a mole.
    if backing:
        gr = s * 0.032
        gx, gy = s * 0.845, s * 0.845
        d.ellipse([gx - gr, gy - gr, gx + gr, gy + gr], fill=GREEN)

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate the VRAMHog icon")
    ap.add_argument("--preview", action="store_true", help="also write a 512px preview")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    sizes = [16, 24, 32, 48, 64, 128, 256]
    imgs = {n: render(n) for n in sizes}

    ico = root / "assets" / "vramhog.ico"
    # Save from the LARGEST frame. Pillow silently discards any requested size
    # bigger than the image it is called on, so saving from the 16px frame
    # yields a single-frame 16px .ico -- which still "works" everywhere, just
    # blurrily. Hence the verification below.
    largest = imgs[max(sizes)]
    largest.save(
        ico,
        format="ICO",
        sizes=[(n, n) for n in sizes],
        append_images=[imgs[n] for n in sizes if n != max(sizes)],
    )

    written = sorted(n for n, _ in Image.open(ico).ico.sizes())
    if written != sizes:
        raise SystemExit(f"ICO is missing sizes: wrote {written}, wanted {sizes}")
    print("wrote", ico, f"({len(written)} sizes: {written})")

    logo = root / "docs" / "logo.png"
    logo.parent.mkdir(parents=True, exist_ok=True)
    render(256).save(logo)
    print("wrote", logo)

    if args.preview:
        prev = root / "assets" / "iconpreview.png"
        render(512).save(prev)
        print("wrote", prev)


if __name__ == "__main__":
    main()
