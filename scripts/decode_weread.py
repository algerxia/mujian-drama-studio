"""按 weread.koplugin 的算法解码 EPUB 章节分片 e_0/e_1/e_3。"""
import base64
import hashlib
from pathlib import Path

B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def checked_body(response_text: str) -> str:
    if not response_text or len(response_text) <= 32:
        return ""
    expected = response_text[:32].upper()
    body = response_text[32:]
    actual = hashlib.md5(body.encode("utf-8")).hexdigest().upper()
    if actual != expected:
        raise ValueError(f"shard MD5 mismatch expected={expected} actual={actual}")
    return body


def swap_positions(encoded: str):
    length = len(encoded)
    if length < 4:
        return []
    if length < 11:
        return [0, 2]
    n = min(4, (length + 9) // 10)
    tmp = []
    for i in range(length, length - n, -1):
        byte = ord(encoded[i - 1])
        # Lua: build binary string then tonumber(bin, 4)
        value = int(bin(byte)[2:], 4)
        tmp.append(str(value))
    tmp = "".join(tmp)
    result = []
    m = length - n - 2
    step = len(str(m))
    i = 1
    while len(result) < 10 and i + step - 1 < len(tmp):
        # Lua sub(i, i+step-1)
        result.append(int(tmp[i - 1:i - 1 + step] or "0") % m)
        end2 = min(i + step, len(tmp))
        if i + 1 <= len(tmp):
            # Lua sub(i+1, end2)
            result.append(int(tmp[i:end2] or "0") % m)
        i += step
    return result


def reverse_swaps(encoded: str, positions):
    chars = list(encoded)
    # Lua for i = #positions, 1, -2; inner k = 1, 0, -1
    for i in range(len(positions), 0, -2):
        for k in (1, 0):
            left = positions[i - 1] + k + 1
            right = positions[i - 2] + k + 1
            chars[left - 1], chars[right - 1] = chars[right - 1], chars[left - 1]
    return "".join(chars)


def decode_encoded_body(body: str) -> str:
    if not body:
        return ""
    encoded = body[1:]  # drop first char
    restored = reverse_swaps(encoded, swap_positions(encoded))
    restored = restored.replace("-", "+").replace("_", "/")
    pad = len(restored) % 4
    if pad:
        restored += "=" * (4 - pad)
    restored = "".join(c for c in restored if c in B64 or c == "=")
    return base64.b64decode(restored).decode("utf-8", "replace")


def decode_content_shards(e0: str, e1: str, e3: str) -> str:
    body = checked_body(e0) + checked_body(e1) + checked_body(e3)
    return decode_encoded_body(body)


if __name__ == "__main__":
    api = Path("data/review/weread/api")
    files = {
        k: (api / f"https_weread_qq_com_web_book_chapter_e_{k}.txt").read_text(encoding="utf-8")
        for k in ("0", "1", "3")
    }
    html = decode_content_shards(files["0"], files["1"], files["3"])
    print("decoded chars", len(html))
    print(html[:600])
