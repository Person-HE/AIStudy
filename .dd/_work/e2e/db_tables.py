import sqlite3
con = sqlite3.connect(r"file:C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e\aistudy.db?mode=ro", uri=True)
tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
print(tables)
