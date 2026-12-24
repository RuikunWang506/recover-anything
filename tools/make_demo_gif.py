"""Make the README's demo GIF (docs/demo.gif) from a real run on a simulated card.

    python tools/make_demo_gif.py docs/demo.gif [WORKDIR]

It builds a 1 GB simulated FAT32 card (24 photos shot, every other one deleted,
bigger photos shot into the holes so several are split into pieces, then the
card formatted), runs `recover-anything triage` and `recover-anything recover`
on it, and draws their output exactly as printed, followed by the recovered
photos. Nothing in the GIF is typed by hand except the two commands.
The card and the recovered files go in WORKDIR/Desktop (a temporary folder by
default); the "Saved to" line shows that path. The committed GIF used /home/you.
Needs Pillow and the DejaVu Sans Mono and Inter fonts (Linux paths below).
"""
import os
import subprocess
import sys
import tempfile
import textwrap

from PIL import Image, ImageDraw, ImageFont

out = os.path.abspath(sys.argv[1])
demo = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else tempfile.mkdtemp(prefix="ra-demo-")
desk = os.path.join(demo, "Desktop")
os.makedirs(desk, exist_ok=True)
from recover_anything.simcard import scenarios as S  # noqa: E402

sc = S.fragmented(desk, n=24, size=1024**3, cluster_size=8192)
os.rename(sc.image, os.path.join(desk, "sdcard.img"))
env = dict(os.environ, COLUMNS="80")
for cmd, log in ((["triage", "sdcard.img"], "triage.txt"), (["recover", "sdcard.img", "-o", "Recovered"], "recover.txt")):
    with open(os.path.join(demo, log), "w", encoding="utf-8") as f:
        subprocess.run([sys.executable, "-m", "recover_anything", *cmd], cwd=desk, env=env, stdout=f, stderr=subprocess.STDOUT, check=True)
os.symlink(os.path.join(desk, "Recovered"), os.path.join(demo, "Recovered"))
W, H = 960, 600
BG, BAR = (24, 26, 31), (40, 43, 51)
FG, DIM, GREEN, YELLOW, CYAN = (230, 232, 236), (150, 155, 165), (120, 210, 140), (240, 200, 110), (120, 190, 240)
MONO = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 15)
MONO_B = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 15)
SANS = ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-Medium.otf", 14)
SANS_B = ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", 22)
LH, X0, Y0, COLS = 21, 20, 50, 100
MAX_LINES = (H - Y0 - 16) // LH


def wrap(lines):
    res = []
    for ln, col in lines:
        if not ln.strip():
            res.append(("", col))
            continue
        indent = len(ln) - len(ln.lstrip())
        for i, part in enumerate(textwrap.wrap(ln.strip(), COLS - indent - (2 if indent else 0))):
            res.append((" " * (indent + (2 if i and indent else 0)) + part, col))
    return res


def colour_for(line):
    s = line.strip()
    if s.startswith("Chances:"):
        return GREEN
    if s.startswith("- ") and not line.startswith("  "):
        return DIM
    if s.endswith(("recovered.", "kept their original names.", "rebuilt from scattered pieces.")):
        return GREEN
    if s.startswith(("Saved to", "Report:")):
        return CYAN
    return FG


def frame(lines, title):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 34], fill=BAR)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([16 + i * 20, 11, 28 + i * 20, 23], fill=c)
    d.text((W // 2, 17), title, font=SANS, fill=DIM, anchor="mm")
    shown = lines[-MAX_LINES:]
    for i, (txt, col) in enumerate(shown):
        y = Y0 + i * LH
        if txt.startswith("$ "):
            d.text((X0, y), "$", font=MONO_B, fill=GREEN)
            d.text((X0 + 18, y), txt[2:], font=MONO_B, fill=FG)
        else:
            d.text((X0, y), txt, font=MONO, fill=col)
    return im


TITLE = "Formatted SD card (simulated)  ·  Recover Anything"
frames, durations = [], []


def add(img, ms):
    frames.append(img)
    durations.append(ms)


screen = []


def type_cmd(cmd):
    for k in range(0, len(cmd) + 1, 3):
        add(frame(screen + [("$ " + cmd[:k] + "▌", FG)], TITLE), 45)
    screen.append(("$ " + cmd, FG))
    add(frame(screen, TITLE), 400)


def show(lines, per_line=120, pause=1200):
    for ln in wrap([(l, colour_for(l)) for l in lines]):
        screen.append(ln)
        add(frame(screen, TITLE), per_line)
    add(frame(screen, TITLE), pause)


read = lambda n: open(os.path.join(demo, n), encoding="utf-8").read().rstrip("\n").splitlines()

screen.append(("# The card was formatted. Its file list is empty.", DIM))
add(frame(screen, TITLE), 900)
type_cmd("recover-anything triage sdcard.img")
tri = read("triage.txt")
show(tri[:7], per_line=90, pause=1800)

screen.clear()
add(frame(screen, TITLE), 200)
type_cmd("recover-anything recover sdcard.img -o Recovered")
rec = read("recover.txt")
stages = [l for l in rec if l.startswith("- ")]
summary = [l for l in rec if l and not l.startswith("- ")]
show(stages, per_line=380, pause=300)
screen.append(("", FG))
show(summary, per_line=220, pause=2200)

# Final card: the recovered photos with their original names.
photos_dir = os.path.join(demo, "Recovered", "Photos")
paths = sorted(os.path.join(r, f) for r, _, fs in os.walk(photos_dir) for f in fs if f.upper().endswith(".JPG"))[:12]
sheet = Image.new("RGB", (W, H), (250, 250, 248))
d = ImageDraw.Draw(sheet)
got = next(l for l in rec if l.endswith("recovered.")).split()[0]
rebuilt = next((l.split()[0] for l in rec if l.strip().endswith("rebuilt from scattered pieces.")), "0")
d.text((W // 2, 40), "%s of %d photos back, %s rebuilt from scattered pieces" % (got, len(sc.truth), rebuilt), font=SANS_B, fill=(20, 22, 26), anchor="mm")
d.text((W // 2, 70), "Original file names kept after the format. Every photo checked before it counts.", font=SANS, fill=(90, 95, 105), anchor="mm")
tw, th, gap, cols = 200, 128, 16, 4
x0 = (W - (cols * tw + (cols - 1) * gap)) // 2
for i, p in enumerate(paths):
    im = Image.open(p)
    im.thumbnail((tw, th))
    x, y = x0 + (i % cols) * (tw + gap), 96 + (i // cols) * (th + 36)
    sheet.paste(im, (x + (tw - im.width) // 2, y + (th - im.height) // 2))
    d.text((x + tw // 2, y + th + 12), os.path.basename(p), font=SANS, fill=(60, 64, 72), anchor="mm")
add(sheet, 4500)

frames[0].save(out, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
print(out, len(frames), "frames", os.path.getsize(out) // 1024, "KB")
