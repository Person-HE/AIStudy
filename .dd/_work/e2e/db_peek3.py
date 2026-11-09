import sqlite3
con = sqlite3.connect(r"file:C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e\aistudy.db?mode=ro", uri=True)
row = con.execute("SELECT sql FROM sqlite_master WHERE name='review_task'").fetchone()
print(row[0])
con.close()
