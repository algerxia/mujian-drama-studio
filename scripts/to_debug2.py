from PIL import Image
import sys
p = sys.argv[1]
im = Image.open(p).convert("RGB").convert("L")
w, h = im.size
print("size", w, h)
rows = []
for y in range(h):
    hist = im.crop((0, y, w, y + 1)).histogram()
    total = sum(hist) or 1
    rows.append(sum(hist[200:]) / total)
# print intervals where >0.6
def bands(vals, thr):
    out = []
    start = None
    for i, v in enumerate(vals):
        if v > thr and start is None:
            start = i
        elif v <= thr and start is not None:
            out.append((start, i, round(max(vals[start:i]), 2)))
            start = None
    if start is not None:
        out.append((start, len(vals), round(max(vals[start:]), 2)))
    return out
print("row bands >0.6:", bands(rows, 0.6)[:30])
print("row bands >0.4:", bands(rows, 0.4)[:30])
cols = []
for x in range(w):
    hist = im.crop((x, 0, x + 1, h)).histogram()
    total = sum(hist) or 1
    cols.append(sum(hist[200:]) / total)
print("col bands >0.6:", bands(cols, 0.6)[:30])
print("col bands >0.4:", bands(cols, 0.4)[:30])
# brightness means per 32 rows
print("row means:", [(y, round(sum(im.crop((0, y, w, min(h, y + 32))).resize((1, 1)).getpixel((0, 0))), 1)) for y in range(0, h, 32)])
