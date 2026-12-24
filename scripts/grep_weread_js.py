from pathlib import Path

needles = [
    "/web/book/chapter",
    "chapterInfos",
    "/web/book/read",
    "/web/book/info",
    "chapter/e_",
    "book/chapter/",
    "bookmarklist",
]
base = Path("data/review/weread/js")
for p in sorted(base.glob("*.js")):
    data = p.read_text(encoding="utf-8", errors="ignore")
    for n in needles:
        start = 0
        hits = 0
        while True:
            i = data.find(n, start)
            if i < 0:
                break
            print(f"--- {p.name} {n} @ {i}")
            print(data[max(0, i - 300):i + 500].replace("\n", " "))
            start = i + len(n)
            hits += 1
            if hits >= 3:
                break
