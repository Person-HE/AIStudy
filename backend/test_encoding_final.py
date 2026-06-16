import httpx

r = httpx.post("http://localhost:8000/api/auth/login", json={"username": "moji_user", "password": "moji2026"})
token = r.json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}

r = httpx.get("http://localhost:8000/api/kb/", headers=headers)
kb_id = r.json()[0]["id"]

md = "## 测试中文编码\n\n这是测试内容。\n\n### 子标题\n\n子标题内容。"
r = httpx.post(f"http://localhost:8000/api/kb/{kb_id}/import-md", headers=headers, json={"content": md})
print(f"Status: {r.status_code}")
nodes = r.json()
for n in nodes:
    is_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in (n.get("title") or ""))
    print(f"Title: {n['title']} | Chinese: {is_chinese}")
