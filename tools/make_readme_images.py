"""Remake the README's docs/before-after.jpg and docs/report.jpg from a real run.

    python tools/make_readme_images.py docs [WORKDIR]

It builds the self-test's "heavily fragmented, then formatted" FAT32 card (60
photos cut from the real CC0 photos in simcard/photos/), recovers it into
WORKDIR/Desktop/Recovered, and then:

- before-after.jpg: one photo that was split into 3 or more pieces. Left, the
  bytes read straight on from its first cluster in disk order (what a plain
  carver saves); right, the file Recover Anything saved.
- report.jpg: the top of the run's report.html, screenshotted with headless
  Chrome through Playwright (dev-only; set CHROME to another Chrome binary).

Needs Pillow, Playwright and the Inter fonts (Linux paths below).
"""
import hashlib
import io
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFile, ImageFont

from recover_anything.simcard import fat32, scenarios as S

out_dir = os.path.abspath(sys.argv[1])
work = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else tempfile.mkdtemp(prefix="ra-readme-")
desk = os.path.join(work, "Desktop")
os.makedirs(desk, exist_ok=True)

# Build the card, noting where each photo's clusters went.
placed = {}
_write = fat32.Fat32Card.write_file


def _note(self, path, data, *a, **k):
    cl = _write(self, path, data, *a, **k)
    placed[hashlib.sha256(data).hexdigest()] = (path, data, list(cl), self.cluster_offset, self.cluster_size)
    return cl


fat32.Fat32Card.write_file = _note
sc = S.fragmented(desk)
fat32.Fat32Card.write_file = _write
card = os.path.join(desk, "sdcard.img")
os.replace(sc.image, card)

env = dict(os.environ, HOME=work, COLUMNS="80")
subprocess.run([sys.executable, "-m", "recover_anything", "recover", card, "-o", os.path.join(desk, "Recovered")],
               cwd=desk, env=env, check=True)

# Pick a photo that was split into the most pieces and came back byte for byte.
recovered = {}
for root, _, files in os.walk(os.path.join(desk, "Recovered", "Photos")):
    for f in files:
        p = os.path.join(root, f)
        recovered[hashlib.sha256(open(p, "rb").read()).hexdigest()] = p


def pieces(cl):
    return 1 + sum(1 for a, b in zip(cl, cl[1:]) if b != a + 1)


frag = [h for h in sc.groups["fragmented"] if h in recovered]
best = max(frag, key=lambda h: (pieces(placed[h][2]), -placed[h][2][0]))
name, data, clusters, offset_of, cs = placed[best]
n_pieces = pieces(clusters)
with open(card, "rb") as f:
    f.seek(offset_of(clusters[0]))
    carved = f.read(len(data))           # straight on in disk order, as a plain carver does
ImageFile.LOAD_TRUNCATED_IMAGES = True
left = Image.open(io.BytesIO(carved))
try:
    left.load()
except Exception:
    pass
left = left.convert("RGB")
right = Image.open(recovered[best]).convert("RGB")

# Compose the before/after picture.
INTER = "/usr/share/fonts/opentype/inter/"
W, H, M, GAP = 2400, 1120, 72, 56
pw = (W - 2 * M - GAP) // 2
ph = pw * 3 // 4
im = Image.new("RGB", (W, H), (245, 244, 240))
d = ImageDraw.Draw(im)
title, sub = ImageFont.truetype(INTER + "Inter-SemiBold.otf", 42), ImageFont.truetype(INTER + "Inter-Regular.otf", 31)
for i, (pic, head, line, col) in enumerate((
        (left, "Carved as one contiguous piece", "What you get when the pieces are glued in disk order", (160, 40, 40)),
        (right, "Rebuilt by Recover Anything", "%d pieces found, put in order, every block verified" % n_pieces,
         (30, 120, 70)))):
    x = M + i * (pw + GAP)
    d.text((x, 60), head, font=title, fill=col)
    d.text((x, 122), line, font=sub, fill=(105, 105, 110))
    tile = pic.resize((pw, ph), Image.LANCZOS)
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, pw - 1, ph - 1], 22, fill=255)
    im.paste(tile, (x, 186), mask)
im.save(os.path.join(out_dir, "before-after.jpg"), quality=86, optimize=True)
print("before-after.jpg:", name, n_pieces, "pieces")

# Screenshot the top of the report.
from playwright.sync_api import sync_playwright  # noqa: E402

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"))
    pg = b.new_page(viewport={"width": 1000, "height": 750}, device_scale_factor=2.4)
    pg.goto("file://" + os.path.join(desk, "Recovered", "report.html"))
    pg.wait_for_load_state("networkidle")
    png = pg.screenshot()
    b.close()
Image.open(io.BytesIO(png)).convert("RGB").save(os.path.join(out_dir, "report.jpg"), quality=86, optimize=True)
print("report.jpg done")
