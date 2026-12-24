import datetime
import json
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

root = Path(r"C:\Users\18656\AppData\Local\Google\Chrome\User Data")
d = json.loads((root / "Local State").read_text(encoding="utf-8"))
print("last_used", d.get("profile", {}).get("last_used"), "last_active", d.get("profile", {}).get("last_active_profiles"))
print("profiles", list(d.get("profile", {}).get("info_cache", {}).keys()))
pc = root / "Profile" / "Network" / "Cookies"
print("profile cookies exists", pc.exists(), "mtime", datetime.datetime.fromtimestamp(pc.stat().st_mtime) if pc.exists() else None)
tmp = Path(tempfile.gettempdir()) / "profile_cookies_copy.sqlite"
try:
    shutil.copy2(pc, tmp)
    print("copied", tmp, os.path.getsize(tmp))
    con = sqlite3.connect(str(tmp))
    rows = con.execute(
        "select host_key,name,length(value),length(encrypted_value) from cookies where host_key like '%weread%' order by name"
    ).fetchall()
    print("weread rows", len(rows))
    for r in rows:
        print(r)
    print("total cookies", con.execute("select count(*) from cookies").fetchone()[0])
    con.close()
except Exception as e:
    print("ERR", repr(e))
