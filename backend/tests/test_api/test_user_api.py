from uuid import uuid4
import pytest


@pytest.mark.asyncio
async def test_register(client):
    response = await client.post("/api/auth/register", json={
        "username": f"newuser_{uuid4().hex[:8]}",
        "password": "test123"
    })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data


@pytest.mark.asyncio
async def test_login(client):
    username = f"loginuser_{uuid4().hex[:8]}"
    await client.post("/api/auth/register", json={"username": username, "password": "test123"})
    response = await client.post("/api/auth/login", json={"username": username, "password": "test123"})
    assert response.status_code == 200
    assert "access_token" in response.json()


@pytest.mark.asyncio
async def test_get_profile(client, auth_headers):
    response = await client.get("/api/user/profile", headers=auth_headers)
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_update_profile(client, auth_headers):
    response = await client.patch("/api/user/profile", headers=auth_headers, json={
        "painPoints": ["注意力不集中", "难以坚持"]
    })
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_unauthorized_access(client):
    response = await client.get("/api/user/profile")
    assert response.status_code == 403
