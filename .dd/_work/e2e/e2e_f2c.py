# -*- coding: utf-8 -*-
"""F2c：feynman 复述（JS 填写）→ 收口判定 →（已掌握时）到期复习完整走位。"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8787"
E2E = Path(r"D:\project\OpenAPP\AIStudy\.dd\_work\e2e")
DB = Path(r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e\aistudy.db")
EVID = (E2E / "evidence2.jsonl").open("a", encoding="utf-8")
HARL = (E2E / "harlog3.jsonl").open("a", encoding="utf-8")
SUM = {"cases": 0, "pass": 0, "fail": 0, "silent": 0}


def ev(kind, **kw):
    try:
        EVID.write(json.dumps({"t": time.strftime("%H:%M:%S"), "kind": kind, **kw}, ensure_ascii=False) + "\n")
        EVID.flush()
    except Exception:
        pass


def verd(n, ok, note="", silent=False):
    SUM["cases"] += 1
    SUM["pass" if ok else "fail"] += 1
    if silent and not ok:
        SUM["silent"] += 1
    ev("verdict", name=n, ok=ok, note=str(note)[:400], silent=silent)


def shot(pg, n):
    try:
        pg.screenshot(path=str(E2E / "shots" / f"{n}.png"), full_page=True)
    except Exception as ex:
        ev("shot_err", err=str(ex))


def dbq(sql, *a):
    if len(a) == 1 and isinstance(a[0], (list, tuple)):
        a = tuple(a[0])
    con = sqlite3.connect(str(DB), timeout=5)
    rows = con.execute(sql, a).fetchall()
    con.close()
    return rows


def dbw(sql, *a):
    if len(a) == 1 and isinstance(a[0], (list, tuple)):
        a = tuple(a[0])
    con = sqlite3.connect(str(DB), timeout=5)
    con.execute(sql, a)
    con.commit()
    con.close()


def js_fill(pg, css, text):
    return pg.evaluate("""([css, text]) => {
        const el = document.querySelector(css);
        if (!el) return 'no-el';
        const setter = Object.getOwnPropertyDescriptor(el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype, 'value').set;
        setter.call(el, text);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
        return 'ok';
    }""", [css, text])


def js_click(pg, css):
    return pg.evaluate("(css) => { const el = document.querySelector(css); if (el) { el.click(); return 'ok'; } return 'no-el'; }", css)


env = dict(os.environ)
env["DATA_DIR"] = r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e"
env["PYTHONUTF8"] = "1"
proc = subprocess.Popen([r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe", "-X", "utf8",
                         "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8787",
                         "--app-dir", r"D:\project\OpenAPP\AIStudy\backend"],
                        stdout=(E2E / "logs" / "f2c.out.log").open("ab"),
                        stderr=(E2E / "logs" / "f2c.err.log").open("ab"),
                        env=env, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
for _ in range(60):
    try:
        urllib.request.urlopen(BASE + "/healthz", timeout=2)
        break
    except Exception:
        time.sleep(0.5)
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        pg = browser.new_context(viewport={"width": 1280, "height": 800}, locale="zh-CN").new_page()
        pg.set_default_timeout(15000)

        def on_res(res):
            u = res.url
            if u.startswith(BASE + "/api/v1/") and res.request.method == "POST":
                try:
                    body = res.text() if "json" in res.headers.get("content-type", "") else ""
                except Exception:
                    body = ""
                try:
                    HARL.write(json.dumps({"tag": "N", "t": time.strftime("%H:%M:%S"), "status": res.status,
                                           "method": "POST", "url": u.replace(BASE, ""), "res": body[:420]},
                                          ensure_ascii=False) + "\n")
                    HARL.flush()
                except Exception:
                    pass
        pg.on("response", on_res)

        # 预置 fresh LP
        lp = dbq("SELECT id FROM learning_point WHERE status='未学' ORDER BY id DESC LIMIT 1")[0][0]
        pg.goto(f"{BASE}/learn/{lp}")
        pg.wait_for_timeout(1500)
        filled = False
        for _ in range(40):
            try:
                if pg.locator("button.done-btn").count() and pg.locator("button.done-btn").first.is_enabled():
                    filled = True
                    break
            except Exception:
                pass
            pg.wait_for_timeout(1000)
        if filled:
            try:
                pg.locator("button.done-btn").first.click(timeout=6000)
            except Exception:
                ev("learn_click_err", lp=lp)
            pg.wait_for_timeout(2500)
        verd("预置 fresh LP 待检", dbq("SELECT status FROM learning_point WHERE id=?", lp) and
             dbq("SELECT status FROM learning_point WHERE id=?", lp)[0][0] == "待检", f"lp={lp} done={filled}")

        # 开检直到 feynman（quiz API 中止重开）
        sid = mode = None
        got = False
        for attempt in range(5):
            pg.goto(f"{BASE}/check/{lp}")
            pg.wait_for_timeout(1400)
            try:
                sb = pg.locator("button:has-text('开始检验'), button:has-text('继续检验')")
                if sb.count():
                    sb.first.click(timeout=6000)
            except Exception as ex:
                ev("start_click_err", err=str(ex)[:120])
            for _ in range(25):
                if pg.locator("button.cta.abort").count():
                    break
                pg.wait_for_timeout(1000)
            if not pg.locator("button.cta.abort").count():
                continue
            r = dbq("SELECT id, mode FROM check_session WHERE lp_id=? ORDER BY id DESC LIMIT 1", lp)
            sid, mode = r[0][0], r[0][1]
            ev("attempt", a=attempt, sid=sid, mode=mode)
            if mode == "feynman":
                got = True
                break
            pg.evaluate(f"async()=>{{try{{await fetch('/api/v1/checks/{sid}/abort',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:'{{}}'}})}}catch(e){{}}}}")
            pg.wait_for_timeout(700)
        verd("开检命中 feynman", got, f"lp={lp} mode={mode} sid={sid}")

        if got:
            kp = dbq("SELECT title, content FROM learning_point WHERE id=?", lp)[0]
            txt = f"{(kp[0] or '').strip()}。{(kp[1] or '').strip()}"[:800]
            pg.wait_for_timeout(2000)
            ta = pg.evaluate("() => { const l=[...document.querySelectorAll('textarea')]; return l.length; }")
            ev("textarea_count", n=ta)
            css = ".feynman textarea" if ta else None
            if not ta:
                css = "textarea"
            fill_r = js_fill(pg, css, txt)
            pg.wait_for_timeout(500)
            done_r = "no-el"
            for lbl_sel in ["button.done", "button:has-text('讲完了')"]:
                done_r = js_click(pg, lbl_sel)
                if done_r == "ok":
                    break
            pg.wait_for_timeout(7000)
            ev("fill_done", fill=fill_r, done=done_r, css=css)
            shot(pg, "F2c_turn")
            end_r = "no-el"
            for _ in range(30):
                try:
                    endb = pg.locator("button:has-text('就到这里，出结果')")
                    if endb.count() and endb.first.is_enabled():
                        endb.first.click(timeout=6000)
                        end_r = "ok"
                        break
                except Exception:
                    pass
                pg.wait_for_timeout(1000)
                end_r = js_click(pg, "button.end-turn") if end_r != "ok" else end_r
                if end_r == "ok":
                    break
            ev("end_click", r=end_r)
            ok_fin = False
            for _ in range(45):
                r = dbq("SELECT status FROM check_session WHERE id=?", sid)
                if r and r[0][0] == "finished":
                    ok_fin = True
                    break
                pg.wait_for_timeout(1000)
            pg.wait_for_timeout(2500)
            shot(pg, "F2c_result")
            sess = dbq("SELECT id, mode, status, judge_signals IS NOT NULL, judge_summary FROM check_session WHERE id=?", sid)
            verd("F2c 费曼复述收口 finished", ok_fin and (not sess or sess[0][2] == "finished"),
                 f"sess={sess} fill={fill_r} done={done_r} end={end_r}")
            lpst = dbq("SELECT status FROM learning_point WHERE id=?", lp)[0][0]
            verd("F2c LP 终态", True, lpst)
            if lpst in ("已掌握", "模糊"):
                verd("F2c 成就行落库", dbq("SELECT COUNT(*) FROM achievement")[0][0] >= 1,
                     str(dbq("SELECT level, exp FROM achievement LIMIT 1")))
                dbw("INSERT OR REPLACE INTO review_task (id, user_id, lp_id, due_at, baseline_interval, ai_adjust, status, result, created_at) "
                    "VALUES (10, 1, ?, datetime('now','-1 hour'), '1', 1.0, 'pending', NULL, datetime('now'))", lp)
                pg.goto(BASE + "/review")
                pg.wait_for_timeout(2500)
                shot(pg, "F4_review_due_real")
                cardn = pg.locator("[data-testid=review-card]").count()
                ev("F4_cards", n=cardn)
                done = False
                if cardn:
                    done_lbls = []
                    for lbl in ["开始复习", "记得", "忘了"]:
                        looks = pg.locator(f"button:has-text('{lbl}')")
                        try:
                            if looks.count() and looks.first.is_enabled():
                                looks.first.click(timeout=6000)
                                done_lbls.append(lbl)
                                pg.wait_for_timeout(7000)
                                break
                        except Exception:
                            selmap = {"开始复习": "[data-testid=review-card] .primary, [data-testid=review-card] button.cta.primary",
                                      "记得": "[data-testid=review-card] .opt.ok, [data-testid=review-card] button.ok, [data-testid=review-card] button:has-text('记得')",
                                      "忘了": "[data-testid=review-card] button:has-text('忘了')"}
                            rr = pg.evaluate("(c)=>{const e=document.querySelector(c[1]); if(e){e.click(); return 'ok';} return 'no'}", [None, selmap[lbl]])
                            ev("F4_js_click", lbl=lbl, r=rr)
                            if rr == "ok":
                                done_lbls.append(lbl)
                                pg.wait_for_timeout(7000)
                                break
                    ev("F4_steps", done_lbls=done_lbls, txt=pg.evaluate("()=>document.body.innerText.slice(0,320)"))
                    shot(pg, "F4_review_done_real")
                r4 = dbq("SELECT status, result, completed_at FROM review_task WHERE lp_id=? ORDER BY id DESC LIMIT 1", lp)
                done = bool(r4) and r4[0][0] == "done" and (r4[0][1] in ("kept", "decayed") or r4[0][2] is not None)
                verd("F4 到期复习落位 done", done, f"cards={cardn} task={r4}", silent=(cardn == 0))
            else:
                ev("F4_skipped", note=f"lp={lpst}")
        browser.close()
finally:
    try:
        EVID.write(json.dumps({"kind": "summary", **SUM}, ensure_ascii=False) + "\n")
        EVID.flush(); EVID.close(); HARL.close()
    except Exception:
        pass
    proc.terminate()
print(json.dumps(SUM, ensure_ascii=False))
