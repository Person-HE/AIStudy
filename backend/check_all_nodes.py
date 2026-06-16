import httpx

r = httpx.post("http://localhost:8000/api/auth/login", json={"username": "moji_user", "password": "moji2026"})
token = r.json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}

r = httpx.get("http://localhost:8000/api/kb/", headers=headers)
kb_id = r.json()[0]["id"]

r = httpx.get(f"http://localhost:8000/api/kb/{kb_id}/nodes/tree", headers=headers)
tree = r.json()

# Check ALL nodes
for node in tree:
    node_id = node["id"]
    r2 = httpx.get(f"http://localhost:8000/api/kb/nodes/{node_id}", headers=headers)
    full = r2.json()
    has_content = bool(full.get("content"))
    is_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in (full.get("content") or ""))
    print(f"{full['title'][:20]:20s} | content_len={len(full.get('content') or ''):4d} | has_content={has_content} | chinese={is_chinese}")
    if has_content:
        print(f"  -> {full['content'][:80]}")
    for child in node.get("children", []):
        r3 = httpx.get(f"http://localhost:8000/api/kb/nodes/{child['id']}", headers=headers)
        fc = r3.json()
        has_c = bool(fc.get("content"))
        is_cn = any("\u4e00" <= ch <= "\u9fff" for ch in (fc.get("content") or ""))
        print(f"  {fc['title'][:18]:18s} | content_len={len(fc.get('content') or ''):4d} | has_content={has_c} | chinese={is_cn}")
        if has_c:
            print(f"    -> {fc['content'][:80]}")
