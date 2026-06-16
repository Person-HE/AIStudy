import sqlite3

conn = sqlite3.connect("moji_study.db")
c = conn.cursor()

# Delete test nodes (the ones with ? characters)
c.execute("DELETE FROM kb_nodes WHERE title LIKE '%????%' OR title LIKE '%测试%' OR title LIKE '%子标题%'")
deleted = c.rowcount
print(f"Deleted {deleted} test nodes")

# Also clean up any nodes with empty titles or content that's just ?
c.execute("DELETE FROM kb_nodes WHERE title = '' OR title IS NULL")
deleted2 = c.rowcount
print(f"Deleted {deleted2} empty title nodes")

conn.commit()
conn.close()
print("Done")
