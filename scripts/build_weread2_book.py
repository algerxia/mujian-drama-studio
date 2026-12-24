"""解码《小说写作：叙事技巧指南（第十版）》全部章节，生成 TXT/HTML 和元数据。"""
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from decode_weread import decode_content_shards  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data/review/weread2"
INFO = json.loads((BASE / "chapter_infos.json").read_text(encoding="utf-8"))
CHAPTERS = INFO["data"][0]["updated"]
SHARDS = BASE / "shards_by_c"
OUT = BASE / "book"
XHTML_OUT = BASE / "xhtml_final"
OUT.mkdir(parents=True, exist_ok=True)
XHTML_OUT.mkdir(parents=True, exist_ok=True)

BLOCK_TAGS = {
    "h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote", "div", "dt", "dd",
    "figcaption", "caption", "td", "th",
}


class BlockParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks = []
        self.buf = []
        self.tag = None
        self.skip = 0

    def flush(self):
        text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        if text and self.tag:
            self.blocks.append((self.tag, text))
        self.buf = []
        self.tag = None

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "br":
            self.buf.append(" ")
            return
        if tag in BLOCK_TAGS:
            self.flush()
            self.tag = tag
            self.buf = []

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag in BLOCK_TAGS and self.tag == tag:
            self.flush()

    def handle_data(self, data):
        if not self.skip and self.tag:
            self.buf.append(data)


def parse_blocks(xhtml_text: str):
    parser = BlockParser()
    parser.feed(xhtml_text)
    if parser.tag:
        parser.flush()
    return parser.blocks


def load_shards(uid: int):
    base = SHARDS / str(uid)
    out = {}
    for k in ("e_0", "e_1", "e_3"):
        p = base / f"{k}.txt"
        if not p.exists():
            raise FileNotFoundError(p)
        out[k] = p.read_text(encoding="utf-8")
    return out


def main():
    summary = []
    sections = []
    for ch in CHAPTERS:
        uid = ch["chapterUid"]
        if uid == 1:
            summary.append({"uid": uid, "title": ch["title"], "status": "skipped (cover)"})
            continue
        try:
            shards = load_shards(uid)
            xhtml = decode_content_shards(shards["e_0"], shards["e_1"], shards["e_3"])
            (XHTML_OUT / f"{uid}.xhtml").write_text(xhtml, encoding="utf-8")
            blocks = parse_blocks(xhtml)
            title_norm = re.sub(r"\s+", "", ch["title"])
            cleaned = []
            skip_leading = True
            for tag, text in blocks:
                if skip_leading and tag in ("h1", "h2", "h3", "h4") and re.sub(r"\s+", "", text) in title_norm:
                    continue
                skip_leading = False
                cleaned.append((tag, text))
            blocks = cleaned
            text_chars = sum(len(t) for _, t in blocks)
            summary.append(
                {
                    "uid": uid,
                    "title": ch["title"],
                    "status": "ok",
                    "wordCount_api": ch.get("wordCount"),
                    "text_chars": text_chars,
                    "blocks": len(blocks),
                }
            )
            sections.append({"uid": uid, "title": ch["title"], "blocks": blocks})
            print(uid, ch["title"], "blocks", len(blocks), "text", text_chars)
        except Exception as exc:  # noqa: BLE001
            summary.append({"uid": uid, "title": ch["title"], "status": "error", "error": repr(exc)})
            print("ERR", uid, repr(exc))

    lines = [
        "小说写作：叙事技巧指南（第十版）（创意写作书系）",
        "作者：珍妮特·伯罗薇  伊丽莎白·斯塔基-弗伦奇",
        "译者：赵俊海",
        "",
    ]
    for sec in sections:
        lines.append(f"===== {sec['title']} =====")
        lines.append("")
        for tag, text in sec["blocks"]:
            if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                lines.append(f"【{text}】")
            else:
                lines.append(text)
            lines.append("")
    txt = "\n".join(lines).strip() + "\n"
    (OUT / "小说写作_3300039361.txt").write_text(txt, encoding="utf-8")

    parts = [
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
        "<title>小说写作：叙事技巧指南（第十版）</title>",
        "<style>body{max-width:900px;margin:40px auto;padding:0 24px;line-height:1.85;font-family:serif} h1,h2,h3{line-height:1.4} .chapter{margin-top:48px} .meta{color:#666} .heading{border-bottom:1px solid #ddd;padding-bottom:8px}</style>",
        "</head><body>",
        "<h1>小说写作：叙事技巧指南（第十版）</h1>",
        '<p class="meta">作者：珍妮特·伯罗薇、伊丽莎白·斯塔基-弗伦奇 · 译者：赵俊海</p>',
    ]
    for sec in sections:
        parts.append(f'<section class="chapter" data-uid="{sec["uid"]}">')
        parts.append(f'<h2>{html.escape(sec["title"])}</h2>')
        for tag, text in sec["blocks"]:
            t = tag if tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote") else "p"
            parts.append(f"<{t}>{html.escape(text)}</{t}>")
        parts.append("</section>")
    parts.append("</body></html>")
    (OUT / "小说写作_3300039361.html").write_text("\n".join(parts), encoding="utf-8")

    meta = {
        "bookId": "3300039361",
        "title": "小说写作：叙事技巧指南（第十版）（创意写作书系）",
        "author": "珍妮特·伯罗薇  伊丽莎白·斯塔基-弗伦奇",
        "translator": "赵俊海",
        "chapters": summary,
        "text_chars": len(txt),
    }
    (OUT / "book_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("TXT", OUT / "小说写作_3300039361.txt", "chars", len(txt))
    print("errors", [s for s in summary if s["status"] == "error"])


if __name__ == "__main__":
    main()
