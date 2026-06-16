import sqlite3

conn = sqlite3.connect("moji_study.db")
c = conn.cursor()
c.execute("SELECT title, content FROM kb_nodes WHERE status='new' AND content IS NOT NULL AND content != '' ORDER BY created_at DESC LIMIT 2")
for row in c.fetchall():
    title_bytes = row[0].encode("utf-8") if row[0] else b""
    content_bytes = row[1].encode("utf-8") if row[1] else b""
    print(f"Title bytes: {title_bytes[:30]}")
    print(f"Content bytes: {content_bytes[:80]}")
    print(f"Title hex: {title_bytes[:30].hex()}")
    print(f"Content hex: {content_bytes[:80].hex()}")
    print("---")
conn.close()
