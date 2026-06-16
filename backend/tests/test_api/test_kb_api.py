import pytest


@pytest.mark.asyncio
async def test_create_kb(client, auth_headers):
    response = await client.post("/api/kb/", headers=auth_headers, json={
        "title": "Test KB",
        "description": "A test knowledge base"
    })
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_list_kb(client, auth_headers):
    response = await client.get("/api/kb/", headers=auth_headers)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


@pytest.mark.asyncio
async def test_kb_crud_flow(client, auth_headers):
    create_resp = await client.post("/api/kb/", headers=auth_headers, json={"title": "CRUD Test KB"})
    assert create_resp.status_code == 200
    kb_id = create_resp.json()["id"]

    update_resp = await client.put(f"/api/kb/{kb_id}", headers=auth_headers, json={"title": "Updated KB"})
    assert update_resp.status_code == 200

    delete_resp = await client.delete(f"/api/kb/{kb_id}", headers=auth_headers)
    assert delete_resp.status_code == 200
