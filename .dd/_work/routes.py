import sys, json
sys.path.insert(0, r"D:\project\OpenAPP\AIStudy\backend")
import app.main as m
app = m.app
hits = []
for r in app.routes:
    try:
        path = getattr(r, "path", "?")
    except Exception:
        continue
    if "/docs" in path or "kbs" in path or path.endswith("/checks/{check_id}/complete"):
        ep = getattr(r, "endpoint", None)
        mod = getattr(ep, "__module__", "builtin")
        fn = getattr(ep, "__name__", "?")
        hits.append((path, getattr(r, "methods", set()), mod + ":" + fn))
for h in hits:
    print(h)
print("TOTAL ROUTES:", len(app.routes))
import app.modules.kbs.router as kr
print("route objs identical:", app.router.routes[0] is not None)
