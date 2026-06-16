import sqlite3

conn = sqlite3.connect("moji_study.db")
c = conn.cursor()
c.execute("SELECT id, title, content FROM kb_nodes WHERE status='new' ORDER BY created_at DESC LIMIT 6")
for row in c.fetchall():
    print(f"ID: {row[0]}")
    print(f"Title: {repr(row[1])}")
    content = row[2] if row[2] else "EMPTY"
    print(f"Content: {repr(content[:120])}")
    print("---")
conn.close()
