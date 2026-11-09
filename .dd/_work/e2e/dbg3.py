# -*- coding: utf-8 -*-
import json, os, subprocess, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
BASE="http://127.0.0.1:8787"
E2E=Path(r"D:\project\OpenAPP\AIStudy\.dd\_work\e2e")
env=dict(os.environ); env["DATA_DIR"]=r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e"; env["PYTHONUTF8"]="1"
proc=subprocess.Popen([r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe","-X","utf8","-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8787","--app-dir",r"D:\project\OpenAPP\AIStudy\backend"],stdout=(E2E/"logs"/"dbg3.out.log").open("ab"),stderr=(E2E/"logs"/"dbg3.err.log").open("ab"),env=env,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
for _ in range(60):
    try: urllib.request.urlopen(BASE+"/healthz",timeout=2); break
    except Exception: time.sleep(0.5)
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(); pg=b.new_context(viewport={"width":1280,"height":800}, locale="zh-CN").new_page()
        pg.goto(BASE+"/check/9"); pg.wait_for_timeout(1500)
        rb=pg.locator("button:has-text('继续检验')")
        if rb.count(): rb.first.click()
        for _ in range(40):
            if pg.locator(".mode-shell").count(): break
            pg.wait_for_timeout(1000)
        info=pg.evaluate("""() => ({
            mode_shell: !!document.querySelector('.mode-shell'),
            headers: [...document.querySelectorAll('header, .k-card')].slice(0,6).map(h=>({cls:h.className.slice(0,80), t:(h.innerText||'').slice(0,40).replace(/\\n/g,'|')})),
            abort: !!document.querySelector('button.cta.abort'),
            textarea: !!document.querySelector('textarea'),
            body_head: document.body.innerText.slice(0,120).replace(/\\n/g,'|'),
        })""")
        print(json.dumps(info, ensure_ascii=False, indent=1))
        if info["abort"]:
            pg.evaluate("()=>{const a=document.querySelector('button.cta.abort'); a.dispatchEvent(new MouseEvent('click',{bubbles:true}));}")
            pg.wait_for_timeout(1200)
            print("confirm_after:", pg.evaluate("()=>!!document.querySelector('.abort-confirm')"),
                  "sess9:", urllib.request.urlopen(BASE+"/api/v1/checks/6").read().decode("utf8")[:120])
        shot_path=str(E2E/"shots"/"dbg3_check9.png")
        pg.screenshot(path=shot_path, full_page=True)
        b.close()
finally:
    proc.terminate()
