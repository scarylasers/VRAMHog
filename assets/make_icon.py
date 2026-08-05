"""Rebuild the VRAMHog icon files from the source artwork.

    assets/vramhog-source.png   the artwork (transparent background)
      -> assets/vramhog.ico     multi-size icon: app, tray, shortcuts, .exe
      -> docs/logo.png          256px square, for the README and the guide

This is a deliberate, opt-in step -- the build does NOT run it, because the
committed .ico is a designed asset and regenerating it on every build would
quietly replace hand-tuned frames with a plain downscale. Run it only after
changing the artwork:

    python assets/make_icon.py
    python assets/make_icon.py --check     # verify, write nothing
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image

SIZES = [16, 24, 32, 48, 64, 128, 256]

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "assets" / "vramhog-source.png"
ICO = ROOT / "assets" / "vramhog.ico"
LOGO = ROOT / "docs" / "logo.png"


def square(img: Image.Image, size: int) -> Image.Image:
    """Fit the artwork into a transparent square, preserving aspect ratio."""
    w, h = img.size
    scale = size / max(w, h)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(
        img.resize((nw, nh), Image.LANCZOS), ((size - nw) // 2, (size - nh) // 2)
    )
    return canvas


def ico_sizes(path: Path) -> list[int]:
    with Image.open(path) as im:
        return sorted(n for n, _ in im.ico.sizes())


def check() -> int:
    """Verify the committed icon has every size we expect. Returns an exit code."""
    if not ICO.exists():
        print(f"MISSING: {ICO}")
        return 1
    have = ico_sizes(ICO)
    # 24px is nice to have (some small-taskbar modes) but Windows scales
    # acceptably from 32, so its absence is a note rather than a failure.
    required = [n for n in SIZES if n != 24]
    missing = [n for n in required if n not in have]
    print(f"{ICO.name}: {have}")
    if missing:
        print(f"FAIL: missing required sizes {missing}")
        return 1
    if 24 not in have:
        print("note: no 24px frame; Windows will scale from 32px")
    print("OK")
    return 0


def build() -> None:
    if not SOURCE.exists():
        raise SystemExit(f"source artwork not found: {SOURCE}")

    src = Image.open(SOURCE).convert("RGBA")
    frames = {n: square(src, n) for n in SIZES}

    # Save from the LARGEST frame: Pillow silently drops any requested size
    # bigger than the image .save() is called on, which yields a single-frame
    # icon that still "works", just blurrily. See the verification below.
    largest = max(SIZES)
    frames[largest].save(
        ICO,
        format="ICO",
        sizes=[(n, n) for n in SIZES],
        append_images=[frames[n] for n in SIZES if n != largest],
    )
    written = ico_sizes(ICO)
    if written != SIZES:
        raise SystemExit(f"ICO is missing sizes: wrote {written}, wanted {SIZES}")
    print(f"wrote {ICO} ({len(written)} sizes: {written})")

    LOGO.parent.mkdir(parents=True, exist_ok=True)
    frames[256].save(LOGO)
    print(f"wrote {LOGO}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--check", action="store_true", help="verify the icon; write nothing"
    )
    args = ap.parse_args()
    if args.check:
        sys.exit(check())
    build()


if __name__ == "__main__":
    main()
