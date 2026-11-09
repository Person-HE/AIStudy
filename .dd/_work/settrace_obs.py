import sys, tempfile, pathlib, threading
sys.path.insert(0, r"D:\project\OpenAPP\AIStudy\backend")
TARGET = r"D:\project\OpenAPP\AIStudy\backend\app\modules\kbs\router.py"
lock = threading.Lock()
lines_seen = set()

def tracer(frame, event, arg):
    if frame.f_code.co_filename == TARGET:
        if event == "line":
            with lock:
                lines_seen.add(frame.f_lineno)
        return tracer
    return tracer

threading.settrace(tracer)
from fastapi.testclient import TestClient
import app.main as main_mod
async def _noop(*a, **k): return None
main_mod.run_worker = _noop
tmp = pathlib.Path(tempfile.mkdtemp())
main_mod.DB_PATH = tmp / "x.db"
with TestClient(main_mod.app) as c:
    kb = c.post("/api/v1/kbs", json={"name": "A"}).json()["kb_id"]
    r1 = c.post(f"/api/v1/kbs/{kb}/docs", json={"type": "note", "content": "n"})
    print("NOTE:", r1.status_code, r1.json())
print("LINES EXECUTED in router.py:", sorted(lines_seen))
