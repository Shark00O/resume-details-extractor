"""Puts several screenshots on one picture. Usage: contact_sheet.py out.png width a.png b.png ..."""
import sys

from PIL import Image

out, w, names = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
ims = [Image.open(n).convert("RGB") for n in names]
ims = [i.resize((w, round(i.height * w / i.width))) for i in ims]
rows = [ims[k:k + 2] for k in range(0, len(ims), 2)]
sheet = Image.new("RGB", (w * 2 + 10, sum(max(i.height for i in r) + 10 for r in rows)), "#888")
y = 0
for r in rows:
    for j, i in enumerate(r):
        sheet.paste(i, (j * (w + 10), y))
    y += max(i.height for i in r) + 10
sheet.save(out)
