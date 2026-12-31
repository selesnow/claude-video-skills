"""Contact sheets of footage, several frames per file.
  sheet.py <folder> <out_prefix> [frames_per_file=4]
"""
import subprocess, io, os, sys
from PIL import Image, ImageDraw
src, out = sys.argv[1], sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 4
EXT = ('.mp4', '.mov', '.jpg', '.jpeg', '.png')
files = sorted(f for f in os.listdir(src) if f.lower().endswith(EXT))
rows = []
for name in files:
    f = os.path.join(src, name)
    still = name.lower().endswith(('.jpg', '.jpeg', '.png'))
    d = 0 if still else float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nw=1:nk=1', f]))
    row = Image.new('RGB', (240 * n, 180))
    for i in range(1 if still else n):
        t = [] if still else ['-ss', str(d * (i + .5) / n)]
        b = subprocess.run(['ffmpeg', '-v', 'error', *t, '-i', f, '-frames:v', '1', '-vf', 'scale=240:180:force_original_aspect_ratio=decrease',
                            '-f', 'image2pipe', '-c:v', 'png', '-'], capture_output=True).stdout
        if b:
            im = Image.open(io.BytesIO(b))
            row.paste(im, (240 * i + (240 - im.width) // 2, (180 - im.height) // 2))
    ImageDraw.Draw(row).text((3, 3), f'{name} {d:.0f}s', fill='yellow')
    rows.append(row)
for p in range(0, len(rows), 8):
    page = Image.new('RGB', (240 * n, 180 * 8))
    for i, r in enumerate(rows[p:p + 8]):
        page.paste(r, (0, 180 * i))
    page.save(f'{out}{p // 8}.jpg', quality=80)
    print(f'{out}{p // 8}.jpg')
