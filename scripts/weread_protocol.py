"""Python port of weread.koplugin protocol.e() for reader URLs/content IDs."""
import hashlib


def e(value) -> str:
    s = str(value)
    h = hashlib.md5(s.encode("utf-8")).hexdigest()
    result = h[:3]
    chunks = []
    if s.isdigit():
        type_flag = "3"
        i = 0
        while i < len(s):
            part = s[i:i + 9]
            chunks.append(format(int(part), "x"))
            i += 9
    else:
        type_flag = "4"
        chunks.append(s.encode("utf-8").hex())
    result += type_flag + "2" + h[-2:]
    for idx, chunk in enumerate(chunks):
        result += f"{len(chunk):02x}" + chunk
        if idx < len(chunks) - 1:
            result += "g"
    if len(result) < 20:
        result += h[:20 - len(result)]
    result += hashlib.md5(result.encode("utf-8")).hexdigest()[:3]
    return result


if __name__ == "__main__":
    for v in ["568797", "1", "10", "11", "12", "13", "14", "15", "16", "17"]:
        print(v, e(v))
