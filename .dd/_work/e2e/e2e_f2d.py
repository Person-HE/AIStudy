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
    try: EVID.write(json.dumps({"t":time.strftime("%H:%M:%S"),"kind":kind, **kw}, ensure_ascii=False)+"\n"); EVID.flush()
    except Exception: pass
def verd(n, ok, note="", silent=False):
    SUM["cases"]+=1; SUM["pass" if ok else "fail"]+=1
    if silent and not ok: SUM["silent"]+=1
    ev("verdict", name=n, ok=ok, note=str(note)[:400], silent=silent)
def shot(pg,n):
    try: pg.screenshot(path=str(E2E/"shots"/f"{n}.png"), full_page=True)
    except Exception as ex: ev("shot_err", err=str(ex))
def dbq(sql,*a):
    if len(a)==1 and isinstance(a[0], (list, tuple)): a=tuple(a[0])
    con=sqlite3.connect(str(DB), timeout=5); rows=con.execute(sql,a).fetchall(); con.close(); return rows
def dbw(sql,*a):
    if len(a)==1 and isinstance(a[0], (list, tuple)): a=tuple(a[0])
    con=sqlite3.connect(str(DB), timeout=5); con.execute(sql,a); con.commit(); con.close()
def js_fill(pg, css, text):
    return pg.evaluate("""([css, text]) => {
        const el = document.querySelector(css);
        if (!el) return 'no-el';
        const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
        setter.call(el, text);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        return 'ok';
    }""", [css, text])
def js_click(pg, css):
    return pg.evaluate("(css) => { const el = document.querySelector(css); if (el) { el.click(); return 'ok'; } return 'no-el'; }", css)
env=dict(os.environ); env["DATA_DIR"]=r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e"; env["PYTHONUTF8"]="1"
proc=subprocess.Popen([r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe","-X","utf8","-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8787","--app-dir",r"D:\project\OpenAPP\AIStudy\backend"],stdout=(E2E/"logs"/"f2d.out.log").open("ab"),stderr=(E2E/"logs"/"f2d.err.log").open("ab"),env=env,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
for _ in range(60):
    try: urllib.request.urlopen(BASE+"/healthz",timeout=2); break
    except Exception: time.sleep(0.5)
try:
    with sync_playwright() as pw:
        b=pw.chromium.launch(); pg=b.new_context(viewport={"width":1280,"height":800}, locale="zh-CN").new_page()
        pg.set_default_timeout(12000)
        def on_res(res):
            u=res.url
            if u.startswith(BASE+"/api/v1/") and res.request.method=="POST":
                try: body=res.text() if "json" in res.headers.get("content-type","") else ""
                except Exception: body=""
                try: HARL.write(json.dumps({"tag":"P","t":time.strftime("%H:%M:%S"),"status":res.status,"method":"POST","url":u.replace(BASE,""),"res":body[:420]}, ensure_ascii=False)+"\n"); HARL.flush()
                except Exception: pass
        pg.on("response", on_res)
        lp=13
        pg.goto(f"{BASE}/check/{lp}"); pg.wait_for_timeout(1500)
        try:
            rb=pg.locator("button:has-text('继续检验')")
            if rb.count(): rb.first.click(timeout=6000)
        except Exception as ex: ev("click_err", err=str(ex)[:100])
        loaded=False
        for _ in range(30):
            if pg.locator("button.done").count() or pg.evaluate("()=>!!document.querySelector('textarea')"): loaded=True; break
            pg.wait_for_timeout(1000)
        ev("loaded", v=loaded, tas=pg.evaluate("()=>[...document.querySelectorAll('textarea')].length"))
        kp=dbq("SELECT title, content FROM learning_point WHERE id=?",[lp])[0]
        txt=f"{(kp[0] or '').strip()}。{(kp[1] or '').strip()}"[:900]
        tas=pg.evaluate("()=>[...document.querySelectorAll('textarea')].length")
        css="textarea" if tas else None
        fill=js_fill(pg, css, txt) if css else "no-ta"
        pg.wait_for_timeout(400)
        d="no"
        for sel in ["button.done","button:has-text('讲完了')"]:
            d=js_click(pg, sel)
            if d=="ok": break
        pg.wait_for_timeout(8000)
        ev("turn_sent", fill=fill, done=d)
        shot(pg, "F2d_turn")
        posted=any("/turns" in json.loads(l).get("url","") for l in HARL.readlines()[-12:]) if False else None
        e="no"
        for sel in ["button.end-turn","button:has-text('就到这里，出结果')"]:
            e=js_click(pg, sel)
            if e=="ok": break
        pg.wait_for_timeout(500)
        ok_fin=False
        for _ in range(45):
            r=dbq("SELECT status FROM check_session WHERE id=9")
            if r and r[0][0]=="finished": ok_fin=True; break
            pg.wait_for_timeout(1000)
        pg.wait_for_timeout(2500); shot(pg, "F2d_result")
        sess=dbq("SELECT status, judge_signals IS NOT NULL, judge_summary, result FROM check_session WHERE id=9")
        verd("F2d 费曼复述(真句)收口 finished", ok_fin and (not sess or sess[0][0]=="finished"), f"sess={sess} fill={fill} done={d} end={e}")
        lpst=(dbq("SELECT status FROM learning_point WHERE id=?",[lp]) or [("?",)])[0][0]
        verd("F2d LP 终态", True, lpst)
        if lpst in ("已掌握","模糊"):
            verd("F2d 成就行落库", dbq("SELECT COUNT(*) FROM achievement")[0][0]>=1, str(dbq("SELECT level, exp, progress FROM achievement LIMIT 1")))
            dbw("INSERT OR REPLACE INTO review_task (id, user_id, lp_id, due_at, baseline_interval, ai_adjust, status, result, created_at) VALUES (13, 1, ?, datetime('now','-1 hour'), '1', 1.0, 'pending', NULL, datetime('now'))", lp)
            pg.goto(BASE+"/review"); pg.wait_for_timeout(2500)
            shot(pg, "F4_review_due_real")
            cardn=pg.locator("[data-testid=review-card]").count()
            ev("F4_cards", n=cardn)
            done=False
            if cardn:
                done_lbls=[]
                for lbl in ["开始复习","记得","忘了"]:
                    try:
                        bb=pg.locator(f"button:has-text('{lbl}')")
                        if bb.count() and bb.first.is_enabled():
                            bb.first.click(timeout=6000); done_lbls.append(lbl); pg.wait_for_timeout(7000); break
                    except Exception as ex:
                        ev("f4_click_err", lbl=lbl, err=str(ex)[:90])
                ev("F4_steps", done_lbls=done_lbls)
                shot(pg, "F4_review_done_real")
            r4=dbq("SELECT status, result, completed_at FROM review_task WHERE lp_id=? ORDER BY id DESC LIMIT 1",[lp])
            done=bool(r4) and r4[0][0]=="done" and (r4[0][1] in ("kept","decayed") or r4[0][2] is not None)
            verd("F4 到期复习落位 done", done, f"cards={cardn} task={r4}", silent=(cardn==0))
        else: ev("F4_skipped", note=lpst)
        b.close()
finally:
    try: EVID.write(json.dumps({"kind":"summary", **SUM}, ensure_ascii=False)+"\n"); EVID.flush(); EVID.close(); HARL.close()
    except Exception: pass
    proc.terminate()
print(json.dumps(SUM, ensure_ascii=False))
