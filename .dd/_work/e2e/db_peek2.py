import sqlite3
con = sqlite3.connect(r"file:C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e\aistudy.db?mode=ro", uri=True)
print("status分布:", con.execute("SELECT status, COUNT(*) FROM learning_point GROUP BY status").fetchall())
print("check_session:", con.execute("SELECT id, lp_id, status, mode FROM check_session ORDER BY id DESC LIMIT 5").fetchall())
print("lp1:", con.execute("SELECT id, status FROM learning_point WHERE id=1").fetchall())
print("review_tasks:", con.execute("SELECT id, lp_id, status, due_at FROM review_task LIMIT 5").fetchall())
con.close()
