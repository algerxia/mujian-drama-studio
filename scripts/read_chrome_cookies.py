"""只读检查 Chrome Cookie 数据库（普通只读模式）。"""
from pathlib import Path
import sqlite3

p = Path(r"C:\Users\18656\AppData\Local\Google\Chrome\User Data\Profile 3\Network\Cookies")
for suffix in ["?mode=ro", "?mode=ro&nolock=1"]:
    uri = p.as_uri() + suffix
    print("URI", uri)
    try:
        con = sqlite3.connect(uri, uri=True, timeout=3)
        rows = con.execute(
            "select host_key,name,length(value),length(encrypted_value),hex(substr(encrypted_value,1,16)),value "
            "from cookies where host_key like '%weread%' or host_key like '%qq.com%' order by host_key"
        ).fetchall()
        print("rows", len(rows))
        for r in rows[:60]:
            print(r)
        con.close()
        break
    except Exception as e:
        print("ERR", repr(e))
