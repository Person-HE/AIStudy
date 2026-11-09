# -*- coding: utf-8 -*-
import json, os, sqlite3, subprocess, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
BASE="http://127.0.0.1:8787"
E2E=Path(r"D:\project\OpenAPP\AIStudy\.dd\_work\e2e")
DB=Path(r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e\aistudy.db")
EVID=(E2E/"evidence2.jsonl").open("a", encoding="utf-8")
HARL=(E2E/"harlog3.jsonl").open("a", encoding="utf-8")
SUM={"cases":0,"pass":0,"fail":0,"silent":0}
def ev(kind, **kw):
    EVID.write(json.dumps({"t":time.strftime("%H:%M:%S"),"kind":kind, **kw}, ensure_ascii=False)+"\n"); EVID.flush()
def verd(n, ok, note="", silent=False):
    SUM["cases"]+=1; SUM["pass" if ok else "fail"]+=1
    if silent and not ok: SUM["silent"]+=1
    ev("verdict", name=n, ok=ok, note=str(note)[:300], silent=silent)
def shot(pg,n):
    try: pg.screenshot(path=str(E2E/"shots"/f"{n}.png"), full_page=True)
    except Exception as ex: ev("shot_err", err=str(ex))
def dbq(sql,*a):
    con=sqlite3.connect(str(DB), timeout=5); rows=con.execute(sql,a).fetchall(); con.close(); return rows
def dbw(sql,*a):
    con=sqlite3.connect(str(DB), timeout=5); con.execute(sql,a); con.commit(); con.close()
env=dict(os.environ); env["DATA_DIR"]=r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e"; env["PYTHONUTF8"]="1"
proc=subprocess.Popen([r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe","-X","utf8","-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8787","--app-dir",r"D:\project\OpenAPP\AIStudy\backend"],stdout=(E2E/"logs"/"final.out.log").open("ab"),stderr=(E2E/"logs"/"final.err.log").open("ab"),env=env,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
for _ in range(60):
    try: urllib.request.urlopen(BASE+"/healthz",timeout=2); break
    except Exception: time.sleep(0.5)
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(); pg=b.new_context(viewport={"width":1280,"height":800}, locale="zh-CN").new_page()
        pg.set_default_timeout(30000)
        posts=[]
        def _req(r):
            if r.url.startswith(BASE) and r.method=="POST" and r.url.rstrip("/").endswith(("checks","complete","abort","answers","checks?")):
                try: pd=r.post_data or ""
                except Exception: pd=""
                posts.append({"t":time.strftime("%H:%M:%S"),"url":r.url.replace(BASE,""),"req":pd[:120]}); HARL.write(json.dumps({"tag":"D","t":time.strftime("%H:%M:%S"),"method":"POST","url":r.url,"req":pd[:250]}, ensure_ascii=False)+"\n"); HARL.flush()
        def _res(res):
            if res.url.startswith(BASE) and res.request.method=="POST" and "/api/" in res.url:
                try: body=res.text() if len(res.url)<1500 else ""
                except Exception: body=""
                HARL.write(json.dumps({"tag":"D","t":time.strftime("%H:%M:%S"),"status":res.status,"url":res.url,"res":body[:300]}, ensure_ascii=False)+"\n"); HARL.flush()
        pg.on("request", _req); pg.on("response", _res)

        # ===== BUG-006 验证：ModeShell 三事件是否真的失联 =====
        pg.goto(BASE+"/check/8"); pg.wait_for_timeout(1500)
        posts.clear()
        pg.evaluate("()=>{const e=document.querySelector('.mode-shell .cta.end'); if(e) e.click();}"); pg.wait_for_timeout(1500)
        end_posts=[p["url"] for p in posts]
        sel=page_sel=None
        try:
            pg.select_option(".mode-shell select", "socratic"); pg.wait_for_timeout(1500)
        except Exception as ex:
            sel=str(ex)
        ev("bug006_probe", end_posts=end_posts, select_result=sel, confirm_after=pg.evaluate("()=>!!document.querySelector('.abort-confirm')"))
        verd("BUG-006 ModeShell 结束/切换事件失联(harlog 无 POST)",
             (not [p for p in end_posts if "/complete" in p or "/checks" in p]) and sel is not None and
             not pg.evaluate("()=>!!document.querySelector('.abort-confirm')"),
             f"end_posts={end_posts} select={sel}")

        # ===== 清理：abort 三个 running quiz 会话（API 通道，绕过 BUG-006，报告记为偏差）=====
        for sid in (5,4,3,2):
            pg.evaluate(f"async()=>{{try{{await fetch('/api/v1/checks/{sid}/abort',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:'{{}}'}})}}catch(e){{}}}}")
            pg.wait_for_timeout(400)
        ev("cleanup_abort", sessions=str(dbq("SELECT id,status FROM check_session ORDER BY id")))
        verd("清理 abort 会话", all(r[1]=="aborted" for r in dbq("SELECT id,status FROM check_session WHERE id<=5")), str(dbq("SELECT id,status FROM check_session ORDER BY id")))

        # ===== F2：lp1 fresh 开检验 → 期待 feynman → 收口 =====
        pg.goto(BASE+"/check/1"); pg.wait_for_timeout(1500)
        st=pg.locator("button:has-text('开始检验'), button:has-text('继续检验')")
        if st.count(): st.first.click()
        loaded=False
        for _ in range(45):
            if pg.locator(".mode-shell").count() and (pg.locator("textarea").count() or pg.locator(".quiz-mode").count()): loaded=True; break
            pg.wait_for_timeout(1000)
        ev("F2_loaded", v=loaded, mode_src=dbq("SELECT mode, mode_source, status FROM check_session WHERE lp_id=1 ORDER BY id DESC LIMIT 1"))
        if loaded:
            turn_ok=0
            ft=pg.locator("textarea").last
            for _ in range(30):
                try:
                    if ft.count() and ft.is_enabled(): break
                except Exception: pass
                pg.wait_for_timeout(1000); ft=pg.locator("textarea").last
            if ft.count():
                ft.fill("不变量先于循环成立，每步保持，终止时给出结论。")
                pg.keyboard.press("Enter"); pg.wait_for_timeout(5000)
                sb=pg.locator("button:has-text('发送')")
                if sb.count() and sb.first.is_enabled(): sb.first.click(); pg.wait_for_timeout(3000)
                turn_ok=1
            pg.wait_for_timeout(3500)
            shot(pg, "F2_feynman_turn")
            posts.clear()
            endbtn=pg.locator("button:has-text('就到这里，出结果')")
            ok_fin=False
            if endbtn.count():
                endbtn.first.click()
                sid=dbq("SELECT id FROM check_session WHERE lp_id=1 ORDER BY id DESC LIMIT 1")[0][0]
                for _ in range(45):
                    r=dbq("SELECT status FROM check_session WHERE id=?", sid)
                    if r and r[0][0]=="finished": ok_fin=True; break
                    pg.wait_for_timeout(1000)
            ev("F2_end_posts", posts=str(posts)[:400], turn_ok=turn_ok)
            sess=dbq("SELECT id, mode, status FROM check_session WHERE lp_id=1 ORDER BY id DESC LIMIT 1")
            verd("F2 收口判定 finished(feynman 通道)", ok_fin and bool(sess) and sess[0][2]=="finished", f"sess={sess} turn={turn_ok}")
            if ok_fin:
                shot(pg, "F2_result")
                lp1=dbq("SELECT status FROM learning_point WHERE id=1")
                verd("F2 LP1 终态落位", bool(lp1) and lp1[0][0] in ("已掌握","模糊","待检"), str(lp1))
                verd("F2 成就行落库", dbq("SELECT COUNT(*) FROM achievement")[0][0]>=1, str(dbq("SELECT level, exp, badges FROM achievement LIMIT 1")))
        else:
            verd("F2 收口判定 finished(feynman 通道)", False, "loaded=False", silent=True)

        # ===== F4：到期复习（lp1 已掌握则插 due past）=====
        lp1s=dbq("SELECT status FROM learning_point WHERE id=1")
        if lp1s and lp1s[0][0] in ("已掌握","模糊"):
            dbw("INSERT OR REPLACE INTO review_task (id, user_id, lp_id, due_at, baseline_interval, ai_adjust, status, result, created_at) VALUES (2, 1, 1, datetime('now','-1 hour'), '1', 1.0, 'pending', NULL, datetime('now'))")
            pg.goto(BASE+"/review"); pg.wait_for_timeout(2500)
            shot(pg, "F4_review_due")
            card=pg.locator("[data-testid=review-card]")
            done=False
            if card.count():
                ev("F4_card_clicked", lbls=[l for l in ["开始复习","记得","忘了"] if pg.locator(f"button:has-text('{l}')").count()])
                for lbl in ["开始复习","记得","忘了"]:
                    bb=pg.locator(f"button:has-text('{lbl}')")
                    if bb.count() and bb.first.is_enabled():
                        bb.first.click(); pg.wait_for_timeout(6000); break
            r4=dbq("SELECT status, result, completed_at FROM review_task WHERE lp_id=1 ORDER BY id DESC LIMIT 1")
            done=bool(r4) and r4[0][0]=="done" and (r4[0][1] in ("kept","decayed") or r4[0][2] is not None)
            verd("F4 到点复习落位 done", done, f"task={r4}")
            shot(pg, "F4_review_done")
        else:
            ev("F4_skipped", note=f"lp1={lp1s}")
        b.close()
finally:
    try: EVID.write(json.dumps({"kind":"summary", **SUM}, ensure_ascii=False)+"\n"); EVID.flush(); EVID.close(); HARL.close()
    except Exception: pass
    proc.terminate()
print(json.dumps(SUM, ensure_ascii=False))
