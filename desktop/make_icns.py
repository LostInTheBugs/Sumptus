#!/usr/bin/env python3
"""Generate desktop/sumptus.icns (macOS icon) from the project emblem.

Recipe (aligned with the Windows icon desktop/sumptus.ico): transparent
square canvas, emblem centred at ~95% of the height.

Usage: python3 desktop/make_icns.py
- on macOS: goes through « iconutil » (Apple's native icns writer);
- elsewhere: writes the icns directly via Pillow (PNG entries, readable by macOS).

Source: backend/app/static/brand/sumptus-icon.png (project emblem).
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "backend" / "app" / "static" / "brand" / "sumptus-icon.png"
OUT = ROOT / "desktop" / "sumptus.icns"

# (iconset file name, pixel size) — standard macOS set
ICONSET = [
    ("icon_16x16.png", 16),
    ("icon_16x16@2x.png", 32),
    ("icon_32x32.png", 32),
    ("icon_32x32@2x.png", 64),
    ("icon_128x128.png", 128),
    ("icon_128x128@2x.png", 256),
    ("icon_256x256.png", 256),
    ("icon_256x256@2x.png", 512),
    ("icon_512x512.png", 512),
    ("icon_512x512@2x.png", 1024),
]


def render(emblem: Image.Image, size: int) -> Image.Image:
    """Emblem centred on a square canvas (content ≈ 95% of the height)."""
    ch = max(1, round(size * 0.95))
    sc = emblem.resize(
        (max(1, round(emblem.width * ch / emblem.height)), ch), Image.LANCZOS
    )
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(sc, ((size - sc.width) // 2, (size - sc.height) // 2))
    return canvas


def main() -> None:
    emblem = Image.open(SRC).convert("RGBA")
    rendered = {size: render(emblem, size) for _, size in ICONSET}
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "icon.iconset"
        iconset.mkdir()
        for name, size in ICONSET:
            rendered[size].save(iconset / name)
        if shutil.which("iconutil"):
            subprocess.run(
                ["iconutil", "-c", "icns", str(iconset), "-o", str(OUT)], check=True
            )
        else:
            # Pillow >= 8.3: icns with PNG entries (32 to 1024 px)
            images = [rendered[size] for _, size in ICONSET]
            images[-1].save(OUT, format="ICNS", append_images=images[:-1])
    print("OK —", OUT)


if __name__ == "__main__":
    main()
