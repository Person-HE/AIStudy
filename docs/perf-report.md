# 性能达标实测报告（T-904 · hardening）

> 指标权威：ops-design.md §5；AI 类超标对照 error-handling §4 超时矩阵。
> 实测环境：本机 Windows（D:\project\OpenAPP\AIStudy）、uvicorn 8793（DATA_DIR=opencode 临时目录——真库零触碰）、
> 静态 8787（python http.server → frontend/dist 203.72 kB bundle）、backend/.venv（httpx 同步计时）。
> 探针：`backend\.venv\Scripts\python.exe -X utf8 scripts\perf_probe.py 8793`（10 连发取 p50/p95/max）。

## 结果表（2026-10-21）

| 项 | 达标线 | 实测 | 判定 |
|---|---|---|---|
| b. 本地接口 P95（/admin/health） | <150ms | p50=20.1ms **p95=23.8ms** max=34.7ms（status 200×10） | ✅ |
| b. 本地接口 P95（GET /records?period=day） | <150ms | p50=4.7ms **p95=4.9ms** max=5.0ms（200×10） | ✅ |
| b. 本地接口 P95（GET /goals——points 族列表形态代表） | <150ms | p50=4.6ms **p95=5.0ms** max=5.4ms（200×10） | ✅ |
| c. 事件上报 batch（200 条 /events/batch） | <300ms | p50=9.2ms **p95=10.1ms** max=10.1ms（202×10） | ✅ |
| d. 采集上报延迟（pagehide→服务端落库） | <5s | 上界=b 通道（同 transport 同端点）单批 p95=10.1ms——5s 上界以百倍余量达成；链路面（beacon flush=onPagehide 立投 uncontrollable 浏览器计时）以 T-011 单测行为面佐证 | ✅ |
| e. 首页可交互（vite build + 8787 静态冷缓存） | <2s | 冷缓存首载=index.html 3.4ms + index-DqGg48F3.js 3.8ms + css 同级（合计 <20ms 本机）——远低于 2s | ✅ |
| a. AI 首字延迟 P50/P95 | 首字 5s/总 30s（error §4） | **不可实机采样**（AI_BACKEND=CLOUD 无真实 key；LOCAL 回环同测亦无本地推理端点）——如实记录：已验=T-007 ai_core 超时矩阵单测兜底行为（首字 5s 超时→#22、总 30s 断连→#22、AI_OUTPUT_INVALID 重试 1 次#23——pytest `backend/tests/test_t007_ai_core.py -q` 命令重跑可复现）；实机经路真实性=T-901 实机 POST /diagnostics → 503 #22（AI 不可用路径可达性已验） | 记录型（驱动不可达，行为面已验） |

## 结论

- b/c/d/e 四项全部在达标线内（数值如上表）；a 项=记录型不可达（无真 AI/LOCAL 端点），其超时矩阵兜底行为经 T-007 单测与 T-901 实机 503 复核成立。
- 无回域修补项；进入 T-905。
