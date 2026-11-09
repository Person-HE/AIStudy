import sys, os
sys.path.insert(0, r"D:\project\OpenAPP\AIStudy\backend")
import coverage
cov = coverage.Coverage(include=[r"*\app\modules\kbs\router.py"], debug=["sys"])
cov.start()
from fastapi.testclient import TestClient
import app.main as main_mod
print("APP FILE:", main_mod.__file__)
print("ROUTER FILE:", __import__("app.modules.kbs.router", fromlist=["router"]).__file__)
print("CWD:", os.getcwd())
print("TEST IN sys.path?", [p for p in sys.path if "tests" in p])
async def _noop(*a, **k): return None
main_mod.run_worker = _noop
import tempfile, pathlib
tmp = tempfile.mkdtemp()
main_mod.DB_PATH = pathlib.Path(tmp) / "x.db"
with TestClient(main_mod.app) as c:
    kb = c.post("/api/v1/kbs", json={"name": "A"}).json()["kb_id"]
    r = c.post(f"/api/v1/kbs/{kb}/docs", json={"type": "note", "content": "n"})
    print("NOTE:", r.status_code, r.json())
cov.stop()
cov.report(include=[r"*\app\modules\kbs\router.py"] if hasattr(cov, "report") else None, show_missing=True) or cov.report(show_missing=True)
