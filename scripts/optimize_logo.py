"""Shrink a logo for the catalog: trim empty borders, fit in 128x128, 256-colour PNG.

usage: python3 scripts/optimize_logo.py <input image> logos/<id>.png   (needs Pillow)
"""
import io, sys
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
img = Image.open(src)
img.load()
img = img.convert("RGBA")
bbox = img.getchannel("A").getbbox()
if bbox:
    img = img.crop(bbox)
for side in (128, 112, 96, 80, 64):
    out = img.copy()
    out.thumbnail((side, side), Image.LANCZOS)
    pal = out.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    buf = io.BytesIO()
    pal.save(buf, "PNG", optimize=True)
    if buf.tell() <= 24 * 1024:
        break
open(dst, "wb").write(buf.getvalue())
print(f"{dst}: {out.size[0]}x{out.size[1]}, {buf.tell()} bytes")
