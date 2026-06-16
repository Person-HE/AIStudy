---
name: docker-rebuild-verify
description: "Rebuild Docker containers and verify all services are healthy. Use after backend/frontend code changes."
---

# Docker Rebuild & Verify

Rebuild affected containers and verify the full stack is healthy. Use after adding new API endpoints, modifying backend code, or changing frontend components.

## When to use

- After adding/modifying backend API endpoints or models
- After changing frontend components or services
- When the user asks to "deploy" or "restart" the stack
- After fixing a bug that requires container rebuild

## Steps

### 1. Rebuild affected containers

**Backend only** (most common — new API/model changes):
```powershell
docker-compose down
docker-compose up -d --build backend-1
```

**Frontend only** (UI component changes):
```powershell
docker-compose down
docker-compose up -d --build frontend-1
```

**Full stack** (cross-cutting changes):
```powershell
docker-compose down
docker-compose up -d --build
```

Working directory: `D:\project\AIStudy`

### 2. Wait for startup
```powershell
Start-Sleep -Seconds 15
```

### 3. Verify service health

```powershell
# Backend
try { Invoke-WebRequest -Uri http://localhost:8000/health -UseBasicParsing -TimeoutSec 3 | Out-Null; Write-Host "Backend: OK" } catch { Write-Host "Backend: DOWN" }

# Frontend
try { Invoke-WebRequest -Uri http://localhost:3000 -UseBasicParsing -TimeoutSec 3 | Out-Null; Write-Host "Frontend: OK" } catch { Write-Host "Frontend: DOWN" }

# Container status
docker-compose ps
```

### 4. Verify via API (optional, for new endpoints)
```powershell
$body = @{username="moji_user"; password="moji2026"} | ConvertTo-Json
$login = Invoke-RestMethod -Uri "http://localhost:3000/api/auth/login" -Method POST -Body $body -ContentType "application/json"
$token = $login.access_token
$headers = @{Authorization="Bearer $token"}
Invoke-RestMethod -Uri "http://localhost:8000/api/kb" -Headers $headers
```

## Service ports

| Service | Port | Check |
|---------|------|-------|
| Frontend | 3000 | HTTP GET |
| Backend | 8000 | `/health` |
| PostgreSQL | 5432 | `docker-compose ps` |
| Redis | 6379 | `docker-compose ps` |
| Qdrant | 6333 | `docker-compose ps` |

## Common issues

- **Backend not picking up new endpoints**: Container wasn't rebuilt. Run `docker-compose up -d --build backend-1`.
- **Frontend shows old code**: Container wasn't rebuilt. Run `docker-compose up -d --build frontend-1`.
- **Docker Desktop disconnected**: Start Docker Desktop, wait 15s, retry.
- **Port conflict**: Check with `docker-compose ps` — a leftover container may hold the port.
