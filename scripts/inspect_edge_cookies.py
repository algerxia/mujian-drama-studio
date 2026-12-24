import sqlite3
from pathlib import Path

for p in sorted(Path(r"C:\Users\18656\AppData\Local\Microsoft\Edge\User Data").glob("*/Network/Cookies")):
    print("===", p, p.stat().st_size)
    try:
        con = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True, timeout=2)
        rows = con.execute(
            "select host_key,name,length(value),length(encrypted_value),expires_utc from cookies where host_key like '%weread%' order by name"
        ).fetchall()
        print("weread rows", len(rows))
        for r in rows:
            print(r)
        con.close()
    except Exception as e:
        print("ERR", repr(e))
