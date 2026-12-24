import sqlite3
p = r"D:\AI\chrome-profile-backup\Network\Cookies"
con = sqlite3.connect(p)
rows = con.execute(
    "select host_key,name,length(value),length(encrypted_value),is_secure,is_httponly,expires_utc "
    "from cookies where host_key like '%weread%' order by name"
).fetchall()
print("weread rows", len(rows))
for r in rows:
    print(r)
print("total", con.execute("select count(*) from cookies").fetchone()[0])
con.close()
