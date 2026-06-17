"""Trim excess whitespace from deck figure PNGs for tighter HTML display."""
from pathlib import Path

from PIL import Image, ImageChops

FIGURES = Path(__file__).resolve().parents[1] / "figures"

def trim_image(path: Path, pad: int = 8) -> None:
    im = Image.open(path).convert("RGB")
    # Background sample from corner (cream or white)
    bg = Image.new("RGB", im.size, im.getpixel((0, 0)))
    diff = ImageChops.difference(im, bg)
    bbox = diff.getbbox()
    if not bbox:
        return
    left, top, right, bottom = bbox
    left = max(0, left - pad)
    top = max(0, top - pad)
    right = min(im.width, right + pad)
    bottom = min(im.height, bottom + pad)
    cropped = im.crop((left, top, right, bottom))
    cropped.save(path)
    print(f"Trimmed {path.name} -> {cropped.size}")

def main() -> None:
    for png in sorted(FIGURES.glob("*.png")):
        trim_image(png)

if __name__ == "__main__":
    main()
