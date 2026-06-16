import sqlite3

conn = sqlite3.connect("moji_study.db")
c = conn.cursor()
c.execute("SELECT title, content FROM kb_nodes ORDER BY created_at DESC LIMIT 3")
for row in c.fetchall():
    t = row[0] or ""
    co = row[1] or ""
    # Check if it's real Chinese or question marks
    is_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in t)
    print(f"Title: {t[:30]} | IsChinese: {is_chinese} | Len: {len(t)}")
    if co:
        is_chinese_c = any("\u4e00" <= ch <= "\u9fff" for ch in co)
        print(f"Content: {co[:50]} | IsChinese: {is_chinese_c} | Len: {len(co)}")
    print("---")
conn.close()
