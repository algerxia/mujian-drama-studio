"""检查所有 Chrome profile 的 WeRead Cookie，寻找用户刚登录的会话。"""
from pathlib import Path
import sqlite3

root = Path(r"C:\Users\18656\AppData\Local\Google\Chrome\User Data")
for p in sorted(root.glob("*/Network/Cookies")):
    print("===", p, "size", p.stat().st_size, "mtime", p.stat().st_mtime)
    try:
        con = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True, timeout=2)
        rows = con.execute(
            "select name,length(value),length(encrypted_value),session,expires_utc "
            "from cookies where host_key like '%weread%' order by name"
        ).fetchall()
        print("weread rows", len(rows))
        for r in rows:
            print(" ", r)
        con.close()
    except Exception as e:
        print(" ERR", repr(e))
