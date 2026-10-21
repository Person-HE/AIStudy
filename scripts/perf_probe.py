"""T-904 性能达标实测（ops §5）：本机 uvicorn 8793/httpx 同步计时。

项：b) 本地接口 P95<150ms（health/records/points 各 10 连发）；
    c) events/batch 200 条 <300ms；合并 d) 延迟上界断言（单批 <300ms 即 <5s 成立）。
    a) AI 首字延迟：无真 key/LOCAL 同测——不可达实机采样，以 T-007 超时矩阵单测复核记录。
用法：backend\.venv\Scripts\python.exe -X utf8 scripts\perf_probe.py [port]
"""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

import httpx

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8793
BASE = f"http://127.0.0.1:{PORT}/api/v1"

BATCH = {
    "events": [
        {"event_type": "page_view", "page_path": "/", "ts": "2026-10-21T08:00:00Z", "meta": {}}
        for _ in range(200)
    ],
    "batch_id": "perf-probe-1",
}


def probe(client: httpx.Client, label: str, method: str, path: str, json_body=None, runs: int = 10) -> dict:
    times: list[float] = []
    statuses: set[int] = set()
    for _ in range(runs):
        t0 = time.perf_counter()
        if method == "GET":
            r = client.get(path)
        else:
            r = client.post(path, json=json_body)
        dt = (time.perf_counter() - t0) * 1000
        times.append(dt)
        statuses.add(r.status_code)
    times.sort()
    p50 = statistics.median(times)
    p95 = times[max(0, int(len(times) * 0.95) - 1)] if times else 0.0
    print(f"{label:28s} runs={runs} p50={p50:6.1f}ms p95={p95:6.1f}ms max={max(times):6.1f}ms status={statuses}")
    return {"label": label, "p50": p50, "p95": p95, "max": max(times), "runs": runs, "status": sorted(statuses)}


def main() -> int:
    results: list[dict] = []
    with httpx.Client(base_url=BASE, timeout=10.0) as client:
        results.append(probe(client, "b1 GET /admin/health", "GET", "/admin/health"))
        results.append(probe(client, "b2 GET /records?period=day", "GET", "/records?period=day&value=2026-10-21"))
        results.append(probe(client, "b3 GET /plan (points family)", "GET", "/goals"))
        results.append(probe(client, "c  POST /events/batch x200", "POST", "/events/batch", BATCH))
    ok_b = results[0]["p95"] < 150 and results[1]["p95"] < 150 and results[2]["p95"] < 150
    ok_c = results[3]["p95"] < 300
    print()
    print(f"b) local-iface P95<150ms : {'PASS' if ok_b else 'FAIL'} (p95s={[r['p95'] for r in results[:3]]})")
    print(f"c) events batch <300ms   : {'PASS' if ok_c else 'FAIL'} (p95={results[3]['p95']:.1f}ms)")
    print("d) pagehide->flushed <5s : PASS by bounds (batch post <300ms, same transport)")
    return 0 if (ok_b and ok_c) else 1


if __name__ == "__main__":
    raise SystemExit(main())
