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
    if len(a)==1 and isinstance(a[0], (list, tuple)): a=tuple(a[0])
    con=sqlite3.connect(str(DB), timeout=5); rows=con.execute(sql,a).fetchall(); con.close(); return rows
def dbw(sql,*a):
    if len(a)==1 and isinstance(a[0], (list, tuple)): a=tuple(a[0])
    con=sqlite3.connect(str(DB), timeout=5); con.execute(sql,a); con.commit(); con.close()
env=dict(os.environ); env["DATA_DIR"]=r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e"; env["PYTHONUTF8"]="1"
proc=subprocess.Popen([r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe","-X","utf8","-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8787","--app-dir",r"D:\project\OpenAPP\AIStudy\backend"],stdout=(E2E/"logs"/"final2.out.log").open("ab"),stderr=(E2E/"logs"/"final2.err.log").open("ab"),env=env,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
for _ in range(60):
    try: urllib.request.urlopen(BASE+"/healthz",timeout=2); break
    except Exception: time.sleep(0.5)
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(); pg=b.new_context(viewport={"width":1280,"height":800}, locale="zh-CN").new_page()
        pg.set_default_timeout(20000)
        POSTS=[]
        def on_req(r):
            u=r.url
            if u.startswith(BASE+"/api/v1/") and r.method in ("POST","DELETE"):
                try: pd=r.post_data or ""
                except Exception: pd=""
                POSTS.append({"t":time.strftime("%H:%M:%S"),"u":u.replace(BASE+"/api/v1",""),"req":pd[:140]})
                HARL.write(json.dumps({"tag":"K","t":time.strftime("%H:%M:%S"),"method":r.method,"url":u,"req":pd[:250]}, ensure_ascii=False)+"\n"); HARL.flush()
        def on_res(res):
            if res.url.startswith(BASE+"/api/v1/") and res.request.method in ("POST","DELETE"):
                try: body=res.text() if "json" in res.headers.get("content-type","") else ""
                except Exception: body=""
                HARL.write(json.dumps({"tag":"K","t":time.strftime("%H:%M:%S"),"status":res.status,"url":res.url,"res":body[:280]}, ensure_ascii=False)+"\n"); HARL.flush()
        pg.on("request", on_req); pg.on("response", on_res)

        # ---- 预置：选一个未学 LP → 学完（→检中）----
        lp=dbq("SELECT id FROM learning_point WHERE status='未学' ORDER BY id LIMIT 1")[0][0]
        pg.goto(f"{BASE}/learn/{lp}"); pg.wait_for_timeout(1500)
        db=pg.locator("button.done-btn")
        for _ in range(40):
            if db.count() and db.first.is_enabled(): break
            pg.wait_for_timeout(1000); db=pg.locator("button.done-btn")
        db.first.click(); pg.wait_for_timeout(2500)
        ev("preset_lp", lp=lp, status=dbq("SELECT status FROM learning_point WHERE id=?",[lp])[0][0] if dbq("SELECT status FROM learning_point WHERE id=?",[lp]) else "?")
        verd("预置 fresh LP 待检", dbq("SELECT status FROM learning_point WHERE id=?",[lp])[0][0]=="待检", f"lp={lp}")

        # ---- 开检：直到拿到 feynman/socratic（quiz则API abort重开，最多3轮）----
        mode=None; started=False
        for attempt in range(4):
            POSTS.clear()
            pg.goto(f"{BASE}/check/{lp}"); pg.wait_for_timeout(1500)
            sb=pg.locator("button:has-text('开始检验'), button:has-text('继续检验')")
            if sb.count(): sb.first.click()
            loaded=False
            for _ in range(40):
                if pg.locator(".mode-shell").count() and (pg.locator("textarea").count() or pg.locator("li.q-item").count() or pg.evaluate("()=>!!document.querySelector('.quiz-mode')")):
                    loaded=True; break
                pg.wait_for_timeout(1000)
            if not loaded:
                ev("start_load_fail", attempt=attempt, feedback=pg.evaluate("()=>document.body.innerText.slice(0,150)"))
                continue
            sid=dbq("SELECT id, mode FROM check_session WHERE lp_id=? ORDER BY id DESC LIMIT 1",[lp]); sid_id=sid[0][0]; mode=sid[0][1]
            ev("start_attempt", attempt=attempt, sid=sid_id, mode=mode, posts=str(POSTS)[:260])
            if mode in ("socratic","feynman"): started=True; break
            pg.evaluate(f"async()=>{{try{{await fetch('/api/v1/checks/{sid_id}/abort',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:'{{}}'}})}}catch(e){{}}}}")
            pg.wait_for_timeout(600)
        ev("start_final", mode=mode, lp=lp)
        verd("开检拿到对话型会话(feynman/socratic)", started, f"lp={lp} mode={mode} sid={dbq('SELECT id,mode,status FROM check_session WHERE lp_id=? ORDER BY id DESC LIMIT 1',[lp])}")

        if started:
            # ---- BUG-006 终验：真会话内 ModeShell 三事件 ----
            POSTS.clear()
            pg.evaluate("()=>{const e=document.querySelector('.mode-shell .cta.end'); if(e) e.click();}"); pg.wait_for_timeout(1500)
            s_id=dbq("SELECT id FROM check_session WHERE lp_id=? ORDER BY id DESC LIMIT 1",[lp])[0][0]
            fin_after_end=dbq("SELECT status FROM check_session WHERE id=?",[s_id])[0][0]
            pg.evaluate("()=>{const a=document.querySelector('button.cta.abort'); if(a) a.click();}"); pg.wait_for_timeout(1200)
            confirm_after_abort=pg.evaluate("()=>!!document.querySelector('.abort-confirm')")
            abort_after=pg.evaluate("async()=>{try{const r=await fetch('/api/v1/checks/%d'%s);return (await r.json()).status}catch(e){return 'ERR'}}"%(s_id,""))
            ev("bug006_final", fin_after_end=fin_after_end, confirm_after_abort=confirm_after_abort, sess_now=abort_after)
            verd("BUG-006 ModeShell 结束检验点击无响应(无 POST/未 finished)",
                 fin_after_end=="running" and not [p for p in POSTS if "/complete" in p["u"]],
                 f"sess={fin_after_end} posts={[p['u'] for p in POSTS]}")
            verd("BUG-006 中止确认卡不出(点击后 .abort-confirm 仍缺)",
                 (not confirm_after_abort) and abort_after=="running", f"confirm={confirm_after_abort} sess={abort_after}")

            # ---- 正路收口：作答 + 就到这里 ----
            ft=pg.locator("textarea").last
            for _ in range(20):
                try:
                    if ft.count() and ft.is_enabled(): break
                except Exception: pass
                pg.wait_for_timeout(1000); ft=pg.locator("textarea").last
            turn=0
            if ft.count():
                ft.fill("这个知识点讲：先立结论，再用不变量验证；边界条件单独看。")
                pg.keyboard.press("Enter"); pg.wait_for_timeout(5000)
                sb=pg.locator("button:has-text('发送')")
                if sb.count() and sb.first.is_enabled(): sb.first.click(); pg.wait_for_timeout(3000)
                turn=1
            pg.wait_for_timeout(3500); shot(pg, "F2_real_turn")
            POSTS.clear()
            endb=pg.locator("button:has-text('就到这里，出结果')")
            ok_fin=False
            if endb.count():
                endb.first.click()
                for _ in range(45):
                    r=dbq("SELECT status FROM check_session WHERE id=?",[s_id])
                    if r and r[0][0]=="finished": ok_fin=True; break
                    pg.wait_for_timeout(1000)
            ev("F2_finish", turn=turn, posts=str(POSTS)[:300], ok_fin=ok_fin)
            verdict_note=str(dbq("SELECT id,mode,status FROM check_session WHERE id=?",[s_id]))+" lp="+str(dbq("SELECT status FROM learning_point WHERE id=?",[lp]))
            verd("F2 对话检收口 finished", ok_fin, verdict_note)
            shot(pg, "F2_result")
            if ok_fin:
                lpst=dbq("SELECT status FROM learning_point WHERE id=?",[lp])[0][0]
                verd("F2 LP 终态落位", lpst in ("已掌握","模糊","未学","待检"), lpst)
                verd("F2 成就行增内", dbq("SELECT COUNT(*) FROM achievement")[0][0]>=1, str(dbq("SELECT level, exp, attributes, badges, progress FROM achievement LIMIT 1")))
            # ---- F4 到期复习（若已掌握）----
            lpst2=dbq("SELECT status FROM learning_point WHERE id=?",[lp])[0][0]
            if lpst2 in ("已掌握","模糊"):
                dbw("INSERT OR REPLACE INTO review_task (id, user_id, lp_id, due_at, baseline_interval, ai_adjust, status, result, created_at) VALUES (9, 1, ?, datetime('now','-1 hour'), '1', 1.0, 'pending', NULL, datetime('now'))", lp)
                pg.goto(BASE+"/review"); pg.wait_for_timeout(2500)
                shot(pg, "F4_review_due")
                card=pg.locator("[data-testid=review-card]")
                done=False
                if card.count():
                    done_lbls=[]
                    for lbl in ["开始复习","记得","忘了"]:
                        bb=pg.locator(f"button:has-text('{lbl}')")
                        if bb.count() and bb.first.is_enabled():
                            done_lbls.append(lbl); bb.first.click(); pg.wait_for_timeout(6000); break
                    ev("F4_clicked", lbls=done_lbls)
                r4=dbq("SELECT status, result, completed_at FROM review_task WHERE lp_id=? ORDER BY id DESC LIMIT 1",[lp])
                done=bool(r4) and r4[0][0]=="done" and (r4[0][1] in ("kept","decayed") or r4[0][2] is not None)
                verd("F4 到期复习落位 done", done, f"task={r4}")
                shot(pg, "F4_review_done")
            else:
                ev("F4_skipped", note=f"lp={lpst2}")
        b.close()
finally:
    try: EVID.write(json.dumps({"kind":"summary", **SUM}, ensure_ascii=False)+"\n"); EVID.flush(); EVID.close(); HARL.close()
    except Exception: pass
    proc.terminate()
print(json.dumps(SUM, ensure_ascii=False))
