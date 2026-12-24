from PIL import Image
import sys
p = sys.argv[1]
im = Image.open(p).convert("RGB")
gray = im.convert("L")
w, h = im.size
print("size", w, h)
# row whiteness via histogram
rows = []
for y in range(h):
    hist = gray.crop((0, y, w, y + 1)).histogram()
    total = sum(hist) or 1
    rows.append(sum(hist[230:]) / total)
# print bands of near-white rows
bands = []
start = None
for y, v in enumerate(rows):
    if v > 0.8 and start is None:
        start = y
    elif v <= 0.8 and start is not None:
        bands.append((start, y))
        start = None
if start is not None:
    bands.append((start, h))
print("white row bands (>0.8):", bands[:20])
cols = []
for x in range(w):
    hist = gray.crop((x, 0, x + 1, h)).histogram()
    total = sum(hist) or 1
    cols.append(sum(hist[230:]) / total)
bands = []
start = None
for x, v in enumerate(cols):
    if v > 0.8 and start is None:
        start = x
    elif v <= 0.8 and start is not None:
        bands.append((start, x))
        start = None
if start is not None:
    bands.append((start, w))
print("white col bands (>0.8):", bands[:20])
