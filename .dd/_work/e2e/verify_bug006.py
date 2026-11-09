# -*- coding: utf-8 -*-
"""BUG-006 修复真浏览器取证：ModeShell 三事件（mode-change/abort-request/end-request）。

流程（每步网络账本+DB 直查+截图三证）：
A. 预置 user-quiz 会话（page fetch POST mode=quiz）→ /check/1 rival 续入 → ModeShell user 模式
B. 切换模式 select→feynman → POST 同 check_id 换模式 → chip 变「费曼复述」
C. 中止检验 → 确认卡出现 → 确认中止 → POST /abort 200 → DB aborted + LP 回待检
D. 重开 quiz → 继续检验 → 结束检验 → POST /complete（AI judge）→ DB finished+signals
"""
from __future__ import annotations

import json
import os
import subprocess
import sqlite3
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8789"
E2E = Path(r"D:\project\OpenAPP\AIStudy\.dd\_work\e2e")
DB = Path(r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e\aistudy.db")
HARL = (E2E / "harlog6.jsonl").open("a", encoding="utf-8")
EVID: list[dict] = []

env = dict(os.environ)
env["DATA_DIR"] = r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e"
env["PYTHONUTF8"] = "1"


def dbq(sql: str, args: tuple) -> list:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def ev(kind: str, **kw) -> None:
    kw["kind"], kw["t"] = kind, time.strftime("%H:%M:%S")
    EVID.append(kw)
    HARL.write(json.dumps(kw, ensure_ascii=False, default=str) + "\n")
    HARL.flush()
    print(kw, flush=True)


def ok(name: str, cond: bool, note: str = "") -> bool:
    ev("verdict", name=name, ok=bool(cond), note=note)
    return bool(cond)


def healthz() -> bool:
    try:
        return urllib.request.urlopen(BASE + "/healthz", timeout=2).status == 200
    except Exception:
        return False


proc = subprocess.Popen(
    [
        r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe",
        "-X", "utf8", "-m", "uvicorn", "app.main:app",
        "--host", "127.0.0.1", "--port", "8789",
        "--app-dir", r"D:\project\OpenAPP\AIStudy\backend",
    ],
    stdout=(E2E / "logs" / "dbg6.out.log").open("ab"),
    stderr=(E2E / "logs" / "dbg6.err.log").open("ab"),
    env=env,
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
)
for _ in range(60):
    if healthz():
        break
    time.sleep(0.5)
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        pg = browser.new_context(viewport={"width": 1280, "height": 800}, locale="zh-CN").new_page()

        def on_resp(r):
            if "/api/v1/" in r.url:
                ev("net", method=r.request.method, url=r.url.split("8789")[-1], status=r.status,
                   post=(r.request.post_data or "")[:120] if r.request.method in ("POST", "PUT") else "")

        pg.on("response", on_resp)
        pg.goto(BASE + "/", wait_until="domcontentloaded")

        # ---- A：预置 user-quiz 会话 → rival 续入（结束/中止/切换三钮共同入口）----
        cid1 = pg.evaluate(
            "async()=>{const r=await fetch('/api/v1/points/1/checks',{method:'POST',"
            "headers:{'Content-Type':'application/json'},body:'{\"mode\":\"quiz\"}'});"
            "if(r.status===409){return -(await r.json()).details.check_id}"
            "return (await r.json()).check_id;}"
        )
        ev("A_create", cid=cid1)
        cid1 = abs(int(cid1))
        lp_q = dbq("SELECT mode, mode_source, status FROM check_session WHERE id=?", (cid1,))
        ok("A1 预置 user-quiz 会话", bool(lp_q) and lp_q[0][1] == "user", str(lp_q))

        pg.goto(BASE + "/check/1", wait_until="domcontentloaded")
        for _ in range(30):
            if pg.locator("button:has-text('继续检验')").count():
                break
            pg.wait_for_timeout(1000)
        rival = pg.locator("button:has-text('继续检验')").first
        rival.click()
        for _ in range(30):
            if pg.locator(".mode-shell").count():
                break
            pg.wait_for_timeout(1000)
        shell = pg.evaluate(
            "()=>({shell:!!document.querySelector('.mode-shell'),"
            "sel:!!document.querySelector('.mode-select select'),"
            "chip:(document.querySelector('.user-chip, .ai-chip')||{}).innerText,"
            "end:!!document.querySelector('button.cta.end:not([disabled])'),"
            "abort:!!document.querySelector('button.cta.abort:not([disabled])'),"
            "end_txt:(document.querySelector('button.cta.end')||{}).innerText,"
            "abort_txt:(document.querySelector('button.cta.abort')||{}).innerText})"
        )
        ok("A2 rival 续入后 ModeShell 呈现（结束/中止/切换三钮 enabled）",
           shell["shell"] and shell["sel"] and shell["end"] and shell["abort"], json.dumps(shell, ensure_ascii=False))
        pg.screenshot(path=str(E2E / "shots" / "G1_bug006_session.png"), full_page=True)

        # ---- B：切换模式（mode-change 事件 → POST 同 check_id 换模式）----
        sel = pg.locator(".mode-select select")
        sel.select_option("feynman")
        chip_seen = ""
        for _ in range(40):
            pg.wait_for_timeout(1000)
            chip_seen = pg.evaluate("()=>(document.querySelector('.user-chip')||{}).innerText||''")
            if "费曼" in chip_seen:
                break
        ok("B1 切换模式 chip=费曼复述（mode-change 事件已送达处理器）", "费曼" in chip_seen,
           f"chip={chip_seen}")
        m = dbq("SELECT mode, mode_source, status FROM check_session WHERE id=?", (cid1,))
        ok("B2 DB 会话更新为 feynman/user", bool(m) and m[0][0] == "feynman" and m[0][1] == "user", str(m))
        pg.screenshot(path=str(E2E / "shots" / "G2_bug006_mode_switched.png"), full_page=True)

        # ---- C：中止检验（abort-request 事件 → 确认卡 → 确认中止 POST /abort）----
        pg.click("button.cta.abort")
        for _ in range(15):
            if pg.locator(".abort-confirm").count():
                break
            pg.wait_for_timeout(500)
        confirm_visible = pg.locator(".abort-confirm").count() > 0
        ok("C1 中止确认卡出现（abort-request 事件已送达处理器）", confirm_visible)
        pg.screenshot(path=str(E2E / "shots" / "G3_bug006_abort_confirm.png"), full_page=True)
        pg.click(".abort-confirm button.danger")
        toast_seen = ""
        for _ in range(20):
            z = dbq("SELECT status, result FROM check_session WHERE id=?", (cid1,))
            if z and z[0][0] == "aborted":
                break
            pg.wait_for_timeout(500)
        sess_after_abort = dbq("SELECT status, result FROM check_session WHERE id=?", (cid1,))
        lp_after_abort = dbq("SELECT status FROM learning_point WHERE id=1", ())
        ok("C2 确认中止落地 aborted + LP 回待检",
           bool(sess_after_abort) and sess_after_abort[0][0] == "aborted"
           and bool(lp_after_abort) and lp_after_abort[0][0] == "待检",
           f"sess={sess_after_abort} lp={lp_after_abort}")

        # ---- D：结束检验（end-request → POST /complete → AI judge → finished）----
        cid2 = pg.evaluate(
            "async()=>{const r=await fetch('/api/v1/points/1/checks',{method:'POST',"
            "headers:{'Content-Type':'application/json'},body:'{\"mode\":\"quiz\"}'});"
            "if(r.status===409){return -(await r.json()).details.check_id}"
            "return (await r.json()).check_id;}"
        )
        cid2 = abs(int(cid2))
        pg.goto(BASE + "/check/1", wait_until="domcontentloaded")
        for _ in range(30):
            if pg.locator("button:has-text('继续检验')").count():
                break
            pg.wait_for_timeout(1000)
        pg.locator("button:has-text('继续检验')").first.click()
        for _ in range(30):
            if pg.locator("button.cta.end").count():
                break
            pg.wait_for_timeout(1000)
        pg.click("button.cta.end")
        y = []
        for _ in range(60):
            y = dbq("SELECT status, result, judge_summary FROM check_session WHERE id=?", (cid2,))
            if y and y[0][0] == "finished":
                break
            pg.wait_for_timeout(1000)
        lp2 = dbq("SELECT status FROM learning_point WHERE id=1", ())
        done = y and y[0][0] == "finished"
        ok("D1 结束检验 → complete → 判定落库 finished（end-request 事件已送达处理器）",
           done, f"sess={y} lp={lp2}")
        pg.screenshot(path=str(E2E / "shots" / "G4_bug006_end_done.png"), full_page=True)

        browser.close()
finally:
    proc.terminate()
    HARL.close()

fail = [e for e in EVID if e.get("kind") == "verdict" and not e.get("ok")]
print("\n=== BUG-006 VERIFY SUMMARY ===",
      f"\nPASS={sum(1 for e in EVID if e.get('kind')=='verdict' and e.get('ok'))}",
      f"FAIL={len(fail)}")
if fail:
    print("FAILED:", json.dumps(fail, ensure_ascii=False, indent=1))
(E2E / "bug006-fix-verify.json").write_text(
    json.dumps(EVID, ensure_ascii=False, indent=1), encoding="utf-8"
)
