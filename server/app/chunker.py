"""小说文本解析、分章与分块。"""
from __future__ import annotations

import codecs
import io
import re
from typing import Any

CHAPTER_RE = re.compile(
    r"(?m)^\s*(第[零一二三四五六七八九十百千万两0-9]{1,8}[章回节卷部集][ \t]*[^\n]{0,40}|"
    r"Chapter\s+\d+[^\n]{0,40}|CHAPTER\s+\d+[^\n]{0,40})\s*$"
)


def _text_quality_score(text: str) -> int:
    """粗略判断解码结果是否像正常文本：中文/可打印字符加分，NUL/控制字符重罚。"""
    if not text:
        return -1
    bad = 0
    good = 0
    cjk = 0
    for ch in text:
        if ch in ("\n", "\r", "\t"):
            continue
        code = ord(ch)
        if ch == "\x00" or ch == "\ufffd" or (code < 32 and ch not in ("\n", "\r", "\t")):
            bad += 1
        elif "\u4e00" <= ch <= "\u9fff":
            cjk += 1
            good += 2
        elif ch.isprintable():
            good += 1
    # 少量 NUL/损坏字符可以清理；大量出现说明解码方向不对
    return good + cjk - bad * 8


def decode_text(data: bytes) -> str:
    """兼容 UTF-8/GBK/GB18030/Big5，并识别常见 UTF-16/UTF-32 编码。

    以前遇到 UTF-16 文本（或被转码污染的文本）会按 GBK/UTF-8 解出一堆 NUL，
    最终在 PostgreSQL 插入时触发 `cannot contain NUL`。这里优先按 BOM 和
    UTF-16 的 NUL 奇偶分布识别编码，再在候选解码结果中选文本质量最高者。
    """
    if not data:
        return ""
    # BOM 优先；UTF-32 LE 的 BOM 以 FF FE 开头，必须先于 UTF-16 判断
    if data.startswith(codecs.BOM_UTF32_LE) or data.startswith(codecs.BOM_UTF32_BE):
        return data.decode("utf-32", errors="replace")
    if data.startswith(codecs.BOM_UTF8):
        return data.decode("utf-8-sig", errors="replace")
    if data.startswith(codecs.BOM_UTF16_LE) or data.startswith(codecs.BOM_UTF16_BE):
        return data.decode("utf-16", errors="replace")

    # 无 BOM 的 UTF-16：ASCII 字符会表现为每隔一个字节出现 NUL。
    if b"\x00" in data:
        zeros_even = data[0::2].count(0)
        zeros_odd = data[1::2].count(0)
        # 至少出现一批有规律的 NUL，才尝试按 UTF-16 解；避免把普通文件中的少量 NUL 误判
        if max(zeros_even, zeros_odd) >= max(4, len(data) // 100):
            enc = "utf-16-le" if zeros_odd >= zeros_even else "utf-16-be"
            try:
                candidate = data.decode(enc)
                if _text_quality_score(candidate) >= 0:
                    return candidate
            except UnicodeDecodeError:
                pass

    # 先尝试不会产生 NUL 的常见单字节/中文编码
    for enc in ("utf-8", "gb18030", "gbk", "big5"):
        try:
            text = data.decode(enc)
            if "\x00" not in text:
                return text
        except UnicodeDecodeError:
            continue

    # 最后在候选编码中选择文本质量最好的，极端情况下再交给 clean_text 清控制字符
    candidates: list[tuple[int, str]] = []
    for enc in ("utf-8", "gb18030", "gbk", "big5", "utf-16-le", "utf-16-be"):
        try:
            text = data.decode(enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
        candidates.append((_text_quality_score(text), text))
    if candidates:
        return max(candidates, key=lambda x: x[0])[1]
    return data.decode("utf-8", errors="ignore")


def extract_text_from_file(filename: str, data: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages)
    return decode_text(data)


def clean_text(text: str) -> str:
    if not text:
        return ""
    # PostgreSQL text 不允许 NUL；同时清理 BOM、替换字符和其他 C0 控制字符
    text = text.replace("\x00", "").replace("\ufeff", "").replace("\ufffd", "")
    text = re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_chapters(text: str, target_chars: int = 4000) -> list[dict[str, Any]]:
    """按「第X章/回/节」分章；没有识别到章节标题时按段落切成约 target_chars 的块。"""
    text = clean_text(text)
    matches = list(CHAPTER_RE.finditer(text))
    chapters: list[dict[str, Any]] = []
    if matches:
        preface = text[: matches[0].start()].strip()
        if len(preface) > 50:
            chapters.append({"title": "序章", "content": preface})
        for i, m in enumerate(matches):
            title = m.group(1).strip()
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            content = text[start:end].strip()
            if content:
                chapters.append({"title": title, "content": content})
    if not chapters:
        paras = re.split(r"(?<=[。！？!?\n])", text)
        buf: list[str] = []
        n = 0
        for p in paras:
            if not p.strip():
                continue
            buf.append(p)
            n += len(p)
            if n >= target_chars:
                chapters.append({"title": f"第{len(chapters) + 1}节", "content": "".join(buf).strip()})
                buf, n = [], 0
        if buf:
            chapters.append({"title": f"第{len(chapters) + 1}节", "content": "".join(buf).strip()})
    for i, ch in enumerate(chapters, start=1):
        ch["index"] = i
    return chapters


def chunk_text(text: str, size: int = 900, overlap: int = 120) -> list[str]:
    text = clean_text(text)
    if not text:
        return []
    paras = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for p in paras:
        while len(p) > size:
            if buf:
                chunks.append(buf)
                buf = ""
            chunks.append(p[:size])
            p = p[size - overlap :]
        if len(buf) + len(p) + 1 <= size:
            buf = (buf + "\n" + p).strip()
        else:
            if buf:
                chunks.append(buf)
            buf = p
    if buf:
        chunks.append(buf)
    if len(chunks) > 1 and overlap > 0:
        merged: list[str] = []
        for i, c in enumerate(chunks):
            if i == 0:
                merged.append(c)
            else:
                prev_tail = chunks[i - 1][-overlap:]
                merged.append((prev_tail + "\n" + c).strip())
        chunks = merged
    return chunks


def split_for_extraction(text: str, max_chars: int = 5500) -> list[str]:
    text = clean_text(text)
    if len(text) <= max_chars:
        return [text] if text else []
    segs = re.split(r"(?<=[。！？!?])", text)
    out: list[str] = []
    buf = ""
    for seg in segs:
        if len(buf) + len(seg) > max_chars and buf:
            out.append(buf.strip())
            buf = seg
        else:
            buf += seg
    if buf.strip():
        out.append(buf.strip())
    # 处理超长段落
    final: list[str] = []
    for s in out:
        while len(s) > max_chars:
            cut = s.rfind("。", 0, max_chars)
            cut = cut + 1 if cut > max_chars // 2 else max_chars
            final.append(s[:cut])
            s = s[cut:]
        if s.strip():
            final.append(s)
    return final
