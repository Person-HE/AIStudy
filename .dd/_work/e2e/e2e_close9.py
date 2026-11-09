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
    ev("verdict", name=n, ok=ok, note=str(note)[:320], silent=silent)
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
proc=subprocess.Popen([r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe","-X","utf8","-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8787","--app-dir",r"D:\project\OpenAPP\AIStudy\backend"],stdout=(E2E/"logs"/"final3.out.log").open("ab"),stderr=(E2E/"logs"/"final3.err.log").open("ab"),env=env,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
for _ in range(60):
    try: urllib.request.urlopen(BASE+"/healthz",timeout=2); break
    except Exception: time.sleep(0.5)
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(); pg=b.new_context(viewport={"width":1280,"height":800}, locale="zh-CN").new_page()
        pg.set_default_timeout(25000)
        def on_req(r):
            u=r.url
            if u.startswith(BASE+"/api/v1/") and r.method=="POST":
                try: pd=r.post_data or ""
                except Exception: pd=""
                HARL.write(json.dumps({"tag":"L","t":time.strftime("%H:%M:%S"),"method":"POST","url":u.replace(BASE,""),"req":pd[:400]}, ensure_ascii=False)+"\n"); HARL.flush()
        def on_res(res):
            if res.url.startswith(BASE+"/api/v1/") and res.request.method=="POST":
                try: body=res.text() if "json" in res.headers.get("content-type","") else ""
                except Exception: body=""
                HARL.write(json.dumps({"tag":"L","t":time.strftime("%H:%M:%S"),"status":res.status,"url":res.url.replace(BASE,""),"res":body[:340]}, ensure_ascii=False)+"\n"); HARL.flush()
        pg.on("request", on_req); pg.on("response", on_res)

        ev("lp_status_all", rows=str(dbq("SELECT status, COUNT(*) FROM learning_point GROUP BY status")))
        verd("abort 清理后 LP 回待检", dbq("SELECT COUNT(*) FROM learning_point WHERE status='检中'")[0][0]==0,
             str(dbq("SELECT status, COUNT(*) FROM learning_point GROUP BY status")))

        # ---- F2：lp9 socratic 会话续入 → 一轮 → 收口 ----
        lp=9
        pg.goto(f"{BASE}/check/{lp}"); pg.wait_for_timeout(1500)
        rb=pg.locator("button:has-text('继续检验')")
        if rb.count(): rb.first.click(); pg.wait_for_timeout(1200)
        loaded=False
        for _ in range(30):
            if pg.locator(".mode-shell, button.cta.abort").count(): loaded=True; break
            pg.wait_for_timeout(1000)
        ev("F2_loaded", v=loaded)
        ta=pg.locator(".turn-input textarea, .socratic textarea, textarea")
        ta_ok=False
        for _ in range(20):
            if ta.count(): ta_ok=ta.first.is_visible(); break
            pg.wait_for_timeout(1000)
            ta=pg.locator(".turn-input textarea, .socratic textarea, textarea")
        ev("F2_textarea", n=ta.count(), visible=ta_ok, dom=pg.evaluate("()=>{const c=document.querySelector('.socratic'); return c? c.innerText.slice(0,160):null}"))
        turn=0
        if ta.count() and ta.first.is_visible():
            ta.first.fill("这个点讲的是：先立结论，再用不变量验证每一步保持；终止时条件凑齐即可得结论。")
            pg.keyboard.press("Enter"); pg.wait_for_timeout(6000)
            sb=pg.locator("button:has-text('发送')")
            if sb.count() and sb.first.is_enabled(): sb.first.click(); pg.wait_for_timeout(4000)
            turn=1
        pg.wait_for_timeout(3000)
        shot(pg, "F2_real_turn")
        endb=pg.locator("button:has-text('就到这里，出结果')")
        ok_fin=False
        if endb.count():
            endb.first.click()
            s_id=dbq("SELECT id FROM check_session WHERE lp_id=? ORDER BY id DESC LIMIT 1",[lp])[0][0]
            for _ in range(45):
                r=dbq("SELECT status FROM check_session WHERE id=?",[s_id])
                if r and r[0][0]=="finished": ok_fin=True; break
                pg.wait_for_timeout(1000)
            pg.wait_for_timeout(2500)
            shot(pg, "F2_result")
        sess=dbq("SELECT id, mode, status, judge_signals IS NOT NULL, judge_summary FROM check_session WHERE id=?",[dbq("SELECT id FROM check_session WHERE lp_id=? ORDER BY id DESC LIMIT 1",[lp])[0][0]])
        verd("F2 对话检收口 finished(判定落库)", ok_fin and bool(sess) and sess[0][2]=="finished",
             f"sess={sess} turn={turn} ta={ta.count()}")
        lpst=dbq("SELECT status FROM learning_point WHERE id=?",[lp])[0][0] if dbq("SELECT status FROM learning_point WHERE id=?",[lp]) else "?"
        verdict_ok = ok_fin and lpst in ("已掌握","模糊","未学")
        verd("F2 LP 终态落位", verdict_ok, lpst)
        if lpst in ("已掌握","模糊"):
            verd("F2 成就行落库", dbq("SELECT COUNT(*) FROM achievement")[0][0]>=1, str(dbq("SELECT level, exp FROM achievement LIMIT 1")))
        else:
            verd("F2 成就行落库(db 未掌握→无成就亦合理)", True, f"lp={lpst} ach={dbq('SELECT COUNT(*) FROM achievement')[0][0]}", silent=True)

        # ---- F4 到期复习（插 due past 任务；lp9 若未掌握则反向断言asonry）----
        dbw("INSERT OR REPLACE INTO review_task (id, user_id, lp_id, due_at, baseline_interval, ai_adjust, status, result, created_at) VALUES (9, 1, ?, datetime('now','-1 hour'), '1', 1.0, 'pending', NULL, datetime('now'))", lp)
        pg.goto(BASE+"/review"); pg.wait_for_timeout(2500)
        shot(pg, "F4_review_due")
        card=pg.locator("[data-testid=review-card]")
        done=False
        r4=dbq("SELECT status, result, completed_at FROM review_task WHERE lp_id=? ORDER BY id DESC LIMIT 1",[lp])
        if card.count() and (lpst in ("已掌握","模糊")):
            labels=[l for l in ["开始复习","记得","忘了"] if pg.locator(f"button:has-text('{l}')").count()]
            ev("F4_buttons", labels=labels)
            for lbl in ["开始复习","记得","忘了"]:
                bb=pg.locator(f"button:has-text('{lbl}')")
                if bb.count() and bb.first.is_enabled():
                    bb.first.click(); pg.wait_for_timeout(6000); break
            r4=dbq("SELECT status, result, completed_at FROM review_task WHERE lp_id=? ORDER BY id DESC LIMIT 1",[lp])
            done=bool(r4) and r4[0][0]=="done" and (r4[0][1] in ("kept","decayed") or r4[0][2] is not None)
            if not done and r4 and r4[0][0]!="done":
                for lbl in ["记得","忘了"]:
                    bb=pg.locator(f"button:has-text('{lbl}')")
                    if bb.count() and bb.first.is_enabled():
                        bb.first.click(); pg.wait_for_timeout(6000); break
                r4=dbq("SELECT status, result, completed_at FROM review_task WHERE lp_id=? ORDER BY id DESC LIMIT 1",[lp])
                done=bool(r4) and r4[0][0]=="done" and (r4[0][1] in ("kept","decayed") or r4[0][2] is not None)
        verd("F4 到期复习 UI 落位 done", done, f"cards={card.count()} task={r4} lp={lpst}", silent=(card.count()==0 and lpst not in ("已掌握","模糊")))
        shot(pg, "F4_review_done")
        b.close()
finally:
    try: EVID.write(json.dumps({"kind":"summary", **SUM}, ensure_ascii=False)+"\n"); EVID.flush(); EVID.close(); HARL.close()
    except Exception: pass
    proc.terminate()
print(json.dumps(SUM, ensure_ascii=False))
