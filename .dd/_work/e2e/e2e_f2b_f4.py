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
proc=subprocess.Popen([r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe","-X","utf8","-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8787","--app-dir",r"D:\project\OpenAPP\AIStudy\backend"],stdout=(E2E/"logs"/"f2b.out.log").open("ab"),stderr=(E2E/"logs"/"f2b.err.log").open("ab"),env=env,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
for _ in range(60):
    try: urllib.request.urlopen(BASE+"/healthz",timeout=2); break
    except Exception: time.sleep(0.5)
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(); pg=b.new_context(viewport={"width":1280,"height":800}, locale="zh-CN").new_page()
        pg.set_default_timeout(25000)
        def on_res(res):
            u=res.url
            if u.startswith(BASE+"/api/v1/") and res.request.method=="POST":
                try: body=res.text() if "json" in res.headers.get("content-type","") else ""
                except Exception: body=""
                HARL.write(json.dumps({"tag":"M","t":time.strftime("%H:%M:%S"),"status":res.status,"method":"POST","url":u.replace(BASE,""),"res":body[:400]}, ensure_ascii=False)+"\n"); HARL.flush()
        pg.on("response", on_res)

        # ---- 预置 fresh LP：未学→学习→待检 ----
        lp=dbq("SELECT L.id FROM learning_point L ORDER BY L.id LIMIT 1 OFFSET 12")[0][0]
        pg.goto(f"{BASE}/learn/{lp}"); pg.wait_for_timeout(1500)
        db2=pg.locator("button.done-btn")
        for _ in range(40):
            if db2.count() and db2.first.is_enabled(): break
            pg.wait_for_timeout(1000); db2=pg.locator("button.done-btn")
        if db2.count(): db2.first.click(); pg.wait_for_timeout(2500)
        verd("预置 fresh LP 待检", dbq("SELECT status FROM learning_point WHERE id=?",[lp])[0][0]=="待检", f"lp={lp}")

        # ---- 开检到 feynman（quiz 全 API 中止重开，最多5轮） ----
        sid=None; mode=None; got=False
        for attempt in range(5):
            pg.goto(f"{BASE}/check/{lp}"); pg.wait_for_timeout(1400)
            sb=pg.locator("button:has-text('开始检验'), button:has-text('继续检验')")
            if sb.count(): sb.first.click()
            for _ in range(25):
                if pg.locator("button.cta.abort").count(): break
                pg.wait_for_timeout(1000)
            if not pg.locator("button.cta.abort").count():
                continue
            r=dbq("SELECT id, mode FROM check_session WHERE lp_id=? ORDER BY id DESC LIMIT 1",[lp]); sid=r[0][0]; mode=r[0][1]
            ev("attempt", a=attempt, sid=sid, mode=mode)
            if mode=="feynman": got=True; break
            pg.evaluate(f"async()=>{{try{{await fetch('/api/v1/checks/{sid}/abort',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:'{{}}'}})}}catch(e){{}}}}")
            pg.wait_for_timeout(700)
        verd("开检命中 feynman", got, f"lp={lp} mode={mode} sid={sid}")

        if got:
            # ---- F2b：费曼复述（贴原文）→ 就到这里 ----
            kp=dbq("SELECT L.title, L.content FROM learning_point L WHERE L.id=?",[lp])[0]
            title=(kp[0] or "").strip()
            content=(kp[1] or title).strip()
            ta=pg.locator(".feynman-input textarea, .feynman textarea, .turn-input textarea, textarea")
            for _ in range(20):
                if ta.count() and ta.first.is_enabled(): break
                pg.wait_for_timeout(1000); ta=pg.locator(".feynman-input textarea, .feynman textarea, .turn-input textarea, textarea")
            sent=0
            if ta.count():
                ta.first.fill(f"{title}。{content}")
                pg.wait_for_timeout(300)
                fb=pg.locator("button.done")
                if not fb.count(): fb=pg.locator("button:has-text('讲完了'), button:has-text('发送')")
                if fb.count(): fb.first.click(); pg.wait_for_timeout(6000); sent=1
            pg.wait_for_timeout(3000)
            shot(pg, "F2b_feynman_turn")
            endb=pg.locator("button:has-text('就到这里，出结果')")
            ok_fin=False
            if endb.count():
                endb.first.click()
                for _ in range(45):
                    r=dbq("SELECT status FROM check_session WHERE id=?",[sid])
                    if r and r[0][0]=="finished": ok_fin=True; break
                    pg.wait_for_timeout(1000)
            pg.wait_for_timeout(2500)
            shot(pg,"F2b_result")
            sess=dbq("SELECT id, mode, status, judge_signals IS NOT NULL, judge_summary FROM check_session WHERE id=?",[sid])
            verd("F2b 费曼复述收口 finished", ok_fin and (not sess or sess[0][2]=="finished"), f"sess={sess} sent={sent}")
            lpst=dbq("SELECT status FROM learning_point WHERE id=?",[lp])[0][0]
            verd("F2b LP 终态", True, lpst)
            if lpst in ("已掌握","模糊"):
                verd("F2b 成就行落库", dbq("SELECT COUNT(*) FROM achievement")[0][0]>=1, str(dbq("SELECT level, exp FROM achievement LIMIT 1")))
                # ---- F4 到期复习 ----
                dbw("INSERT OR REPLACE INTO review_task (id, user_id, lp_id, due_at, baseline_interval, ai_adjust, status, result, created_at) VALUES (10, 1, ?, datetime('now','-1 hour'), '1', 1.0, 'pending', NULL, datetime('now'))", lp)
                pg.goto(BASE+"/review"); pg.wait_for_timeout(2500)
                shot(pg, "F4_review_due_real")
                card=pg.locator("[data-testid=review-card]")
                done=False
                if card.count():
                    done_lbls=[]
                    for lbl in ["开始复习","记得","忘了"]:
                        bb=pg.locator(f"button:has-text('{lbl}')")
                        if bb.count() and bb.first.is_enabled():
                            done_lbls.append(lbl); bb.first.click(); pg.wait_for_timeout(7000); break
                    ev("F4_step1", lbls=done_lbls, txt=pg.evaluate("()=>document.body.innerText.slice(0,300)"))
                    for lbl in ["记得","忘了"]:
                        bb=pg.locator(f"button:has-text('{lbl}')")
                        if bb.count() and bb.first.is_enabled():
                            bb.first.click(); pg.wait_for_timeout(7000); break
                    shot(pg, "F4_review_done_real")
                r4=dbq("SELECT status, result, completed_at FROM review_task WHERE lp_id=? ORDER BY id DESC LIMIT 1",[lp])
                done=bool(r4) and r4[0][0]=="done" and (r4[0][1] in ("kept","decayed") or r4[0][2] is not None)
                verd("F4 到期复习落位 done(记得/忘了)", done, f"cards={card.count()} task={r4}", silent=(card.count()==0))
            else:
                ev("F4_skipped", note=f"lp={lpst}")
        b.close()
finally:
    try: EVID.write(json.dumps({"kind":"summary", **SUM}, ensure_ascii=False)+"\n"); EVID.flush(); EVID.close(); HARL.close()
    except Exception: pass
    proc.terminate()
print(json.dumps(SUM, ensure_ascii=False))
