import httpx

r = httpx.post("http://localhost:8000/api/auth/login", json={"username": "moji_user", "password": "moji2026"})
token = r.json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}

# Get a node with content
r = httpx.get("http://localhost:8000/api/kb/", headers=headers)
kb_id = r.json()[0]["id"]

r = httpx.get(f"http://localhost:8000/api/kb/{kb_id}/nodes/tree", headers=headers)
tree = r.json()

# Find a node with content (check the imported ones)
for node in tree:
    if node.get("parentId") is None and node.get("status") == "new":
        node_id = node["id"]
        r2 = httpx.get(f"http://localhost:8000/api/kb/nodes/{node_id}", headers=headers)
        full_node = r2.json()
        print(f"Title: {full_node['title']}")
        print(f"Content: {full_node['content'][:100] if full_node['content'] else 'EMPTY'}")
        print(f"Content type: {type(full_node['content'])}")
        # Check content encoding
        if full_node['content']:
            is_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in full_node['content'])
            print(f"IsChinese: {is_chinese}")
        print("---")
        break
