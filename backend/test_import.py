import httpx
import json

# Login
r = httpx.post("http://localhost:8000/api/auth/login", json={"username": "moji_user", "password": "moji2026"})
token = r.json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}

# Get KB
r = httpx.get("http://localhost:8000/api/kb/", headers=headers)
kb_id = r.json()[0]["id"]
print(f"KB: {kb_id}")

# Import MD
md_content = """## 测试中文

这是测试内容，包含中文字符。

### 子标题一

子标题一的内容，测试编码是否正确。

### 子标题二

子标题二的内容，包含特殊字符：@#$%^&*()
"""

r = httpx.post(
    f"http://localhost:8000/api/kb/{kb_id}/import-md",
    headers=headers,
    json={"content": md_content},
)
print(f"Status: {r.status_code}")
nodes = r.json()
for n in nodes:
    print(f"Title: {n['title']} | Content: {n['content'][:60]}")
