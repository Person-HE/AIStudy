import sqlite3
con = sqlite3.connect(r"file:C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e\aistudy.db?mode=ro", uri=True)
for t in ["knowledge_base", "knowledge_doc", "diagnostic_result", "plan", "checklist_item",
          "learning_point", "check_session", "review_task", "achievement", "behavior_event",
          "learning_record", "notification", "job_task"]:
    cols = [r[1] for r in con.execute(f"PRAGMA table_info({t})")]
    print(t, "->", cols)
