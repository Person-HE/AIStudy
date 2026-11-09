# -*- coding: utf-8 -*-
import json, os, subprocess, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
BASE="http://127.0.0.1:8787"
E2E=Path(r"D:\project\OpenAPP\AIStudy\.dd\_work\e2e")
DB=Path(r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e\aistudy.db")
env=dict(os.environ); env["DATA_DIR"]=r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e"; env["PYTHONUTF8"]="1"
proc=subprocess.Popen([r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe","-X","utf8","-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8787","--app-dir",r"D:\project\OpenAPP\AIStudy\backend"],stdout=(E2E/"logs"/"dbg.out.log").open("ab"),stderr=(E2E/"logs"/"dbg.err.log").open("ab"),env=env,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
for _ in range(60):
    try:
        urllib.request.urlopen(BASE+"/healthz",timeout=2); break
    except Exception: time.sleep(0.5)
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(); pg=b.new_context().new_page()
        log=[]
        pg.on("request", lambda r: log.append(r.method+" "+r.url) if ("complete" in r.url or "abort" in r.url) else None)
        pg.goto(BASE+"/check/1"); pg.wait_for_timeout(2000)
        rb=pg.locator("button:has-text('继续检验')")
        if rb.count(): rb.first.click()
        for _ in range(30):
            if pg.locator(".mode-shell").count(): break
            pg.wait_for_timeout(1000)
        pg.wait_for_timeout(1500)
        st=pg.evaluate("()=>({mode: !!document.querySelector('.mode-shell'), abort: !!document.querySelector('button.cta.abort'), endturn: !!document.querySelector('.cta.end-turn')})")
        print("DOM:", json.dumps(st))
        # 1) click end-turn (决定性：会不会 POST /complete)
        pg.evaluate("()=>{const e=document.querySelector('.cta.end-turn'); if(e) e.click();}")
        for _ in range(15):
            if any("complete" in u for u in log): break
            pg.wait_for_timeout(1000)
        print("CLICK1 end-turn ->", [u for u in log])
        pg.wait_for_timeout(4000)
        # 2) click abort (both dispatch + native)
        pg.evaluate("()=>{const a=document.querySelector('button.cta.abort'); if(a){a.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true}));}}")
        pg.wait_for_timeout(1200)
        cf=pg.evaluate("()=>({confirm: !!document.querySelector('.abort-confirm'), btns: [...document.querySelectorAll('button')].map(x=>x.innerText.trim()).slice(0,15)})")
        print("AFTER ABORT CLICK:", json.dumps(cf, ensure_ascii=False))
        cf2=pg.locator("button:has-text('确认中止')")
        if cf2.count(): cf2.first.click(); print("CONFIRMED clicked")
        pg.wait_for_timeout(3000)
        print("CLICKS:", [u for u in log])
        import sqlite3
        con=sqlite3.connect(str(DB)); print("sess1:", con.execute("SELECT id,status FROM check_session WHERE id=1").fetchall()); con.close()
        b.close()
finally:
    proc.terminate()
