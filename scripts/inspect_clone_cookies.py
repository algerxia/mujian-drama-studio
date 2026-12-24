import sqlite3
from pathlib import Path

p = Path(r"D:\AI\chrome-weread-profile\Profile 3\Network\Cookies")
print("exists", p.exists(), "size", p.stat().st_size if p.exists() else None)
con = sqlite3.connect(str(p))
rows = con.execute(
    "select host_key,name,length(encrypted_value),length(value),expires_utc,is_secure "
    "from cookies where host_key like '%weread%' or host_key like '%qq.com%' order by host_key"
).fetchall()
print("rows", len(rows))
for r in rows[:80]:
    print(r)
print("total cookies", con.execute("select count(*) from cookies").fetchone()[0])
con.close()
