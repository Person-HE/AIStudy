# -*- coding: utf-8 -*-
"""E2E 终局 v6：rival 续入点击 + quiz 收口 + 中止确认 + 复习落位。"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright, Page

BASE = "http://127.0.0.1:8787"
E2E = Path(r"D:\project\OpenAPP\AIStudy\.dd\_work\e2e")
SHOTS = E2E / "shots"
DB = Path(r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e\aistudy.db")
EVID = (E2E / "evidence2.jsonl").open("a", encoding="utf-8")
HARL = (E2E / "harlog3.jsonl").open("a", encoding="utf-8")
SUMMARY = {"cases": 0, "pass": 0, "fail": 0, "silent": 0}
SVR = {"proc": None, "started": False}


def ev(kind, **kw):
    try:
        EVID.write(json.dumps({"t": time.strftime("%H:%M:%S"), "kind": kind, **kw}, ensure_ascii=False) + "\n")
        EVID.flush()
    except (ValueError, OSError):
        pass


def case(n, pg):
    ev("case_start", name=n, page=pg)


def verdict(n, ok, note="", silent=False):
    SUMMARY["cases"] += 1
    SUMMARY["pass" if ok else "fail"] += 1
    if silent and not ok:
        SUMMARY["silent"] += 1
    ev("verdict", name=n, ok=ok, note=note[:400], silent=silent)


def shot(p: Page, n):
    try:
        p.screenshot(path=str(SHOTS / f"{n}.png"), full_page=True)
    except Exception as ex:
        ev("shot_error", name=n, err=str(ex))


def dbq(sql, *args, write=False):
    if write:
        con = sqlite3.connect(str(DB), timeout=5)
    else:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    try:
        rows = con.execute(sql, args).fetchall()
        if write:
            con.commit()
        return rows
    finally:
        con.close()


def attach(p, tag):
    def _req(r):
        if not r.url.startswith(BASE):
            return
        rec = {"tag": tag, "t": time.strftime("%H:%M:%S"), "method": r.method, "url": r.url}
        try:
            pd = r.post_data
            if pd:
                rec["req"] = pd[:250]
        except Exception:
            pass
        try:
            HARL.write(json.dumps(rec, ensure_ascii=False) + "\n"); HARL.flush()
        except Exception:
            pass

    def _res(res):
        if not res.url.startswith(BASE):
            return
        rec = {"tag": tag, "t": time.strftime("%H:%M:%S"), "status": res.status, "url": res.url}
        try:
            if "/api/" in res.url and "json" in res.headers.get("content-type", ""):
                b = res.text()
                if b and len(b) < 2500:
                    rec["res"] = b[:300]
        except Exception:
            pass
        try:
            HARL.write(json.dumps(rec, ensure_ascii=False) + "\n"); HARL.flush()
        except Exception:
            pass

    p.on("request", _req)
    p.on("response", _res)


def healthz():
    try:
        with urllib.request.urlopen(BASE + "/healthz", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def ensure_server():
    if healthz():
        return
    env = dict(os.environ)
    env["DATA_DIR"] = r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e"
    env["PYTHONUTF8"] = "1"
    proc = subprocess.Popen([r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe", "-X", "utf8",
                             "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8787",
                             "--app-dir", r"D:\project\OpenAPP\AIStudy\backend"],
                            stdout=(E2E / "logs" / "uvicorn.out.log").open("ab"),
                            stderr=(E2E / "logs" / "uvicorn.err.log").open("ab"),
                            env=env, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    SVR["proc"] = proc
    SVR["started"] = True
    for _ in range(60):
        if healthz():
            return
        if proc.poll() is not None:
            raise RuntimeError("server died rc=" + str(proc.returncode))
        time.sleep(0.5)
    raise RuntimeError("healthz timeout")


def stop_server():
    if SVR["started"] and SVR["proc"] and SVR["proc"].poll() is None:
        SVR["proc"].terminate()
        try:
            SVR["proc"].wait(timeout=10)
        except Exception:
            SVR["proc"].kill()
        ev("server", note="stopped")


def wait_until(f, tries=40, gap=1.0):
    for _ in range(tries):
        if f():
            return True
        time.sleep(gap)
    return False


def goto_check(p: Page, lp: int, tries=45) -> bool:
    """goto 检验页；命中 rival 卡时点继续检验；直到会话 UI（mode-shell + 题面/输入）出现。"""
    p.goto(f"{BASE}/check/{lp}")
    p.wait_for_timeout(1500)
    for _ in range(tries):
        rb = p.locator("button:has-text('继续检验')")
        if rb.count():
            rb.first.click()
            p.wait_for_timeout(1200)
        try:
            if p.locator(".mode-shell").count() and p.locator("textarea, button.option, .quiz-mode").count():
                return True
        except Exception:
            pass
        p.wait_for_timeout(1000)
    return False


def quiz_answer_all(p: Page) -> int:
    answered = 0
    items = p.locator("li.q-item")
    n = items.count()
    ev("G2_items", n=n)
    for i in range(n):
        try:
            b = items.nth(i).locator("button.option")
            if b.count() and b.first.is_enabled():
                b.first.click()
                answered += 1
                p.wait_for_timeout(900)
        except Exception as ex:
            ev("quiz_item_err", i=i, err=str(ex))
    return answered


def main():
    ensure_server()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="zh-CN")
            page = ctx.new_page()
            attach(page, "H")
            page.set_default_timeout(30000)

            # ---- F2 收口 lp8 ----
            case("F2-quiz-close lp8", "8")
            loaded = goto_check(page, 8)
            ev("H2_loaded", v=loaded)
            answered = quiz_answer_all(page) if loaded else 0
            end = page.locator("button:has-text('结束检验'), button:has-text('就到这里，出结果')")
            ok_fin = False
            if end.count():
                end.first.click()
                ok_fin = wait_until(
                    lambda: (lambda r: bool(r) and r[0][0] == "finished")(
                        dbq("SELECT status FROM check_session WHERE id = 5")), tries=45)
            sess = dbq("SELECT id, mode, status FROM check_session WHERE id = 5")
            verdict("F2 quiz 完成判定 finished", bool(sess) and sess[0][2] == "finished", str(sess), silent=(not ok_fin))
            lp8 = dbq("SELECT status FROM learning_point WHERE id = 8")
            verdict("F2 LP8 终态落位", bool(lp8) and lp8[0][0] in ("已掌握", "模糊", "待检"), str(lp8))
            if lp8 and lp8[0][0] in ("已掌握", "模糊"):
                verdict("F2 成就徽章行落库", dbq("SELECT COUNT(*) FROM achievement")[0][0] >= 1,
                        str(dbq("SELECT level, exp FROM achievement LIMIT 1")))
            shot(page, "F2_result")

            # ---- F3 中止 lp1 ----
            case("F3-abort-resume lp1", "1")
            ok3 = goto_check(page, 1)
            abv = page.evaluate("""() => {
                const b = document.querySelector('button.cta.abort');
                return b ? {t: b.innerText.trim(), d: b.disabled} : null;
            }""")
            ev("F3_ab_btn", **abv)
            if ok3:
                page.evaluate("() => { const b = document.querySelector('button.cta.abort'); if (b) b.click(); }")
                confirm_visible = wait_until(
                    lambda: page.evaluate("() => !!document.querySelector('.abort-confirm')"), tries=8, gap=0.4)
                if not confirm_visible:
                    page.locator("button:has-text('中止检验')").first.click()
                    page.wait_for_timeout(1200)
                    confirm_visible = page.evaluate("() => !!document.querySelector('.abort-confirm')")
                ev("F3_confirm_visible", v=confirm_visible)
                shot(page, "F3_abort_dialog")
                cf = page.locator("button:has-text('确认中止')")
                if cf.count():
                    cf.first.click()
                    page.wait_for_timeout(2500)
                    ev("F3_confirmed")
            lpst = wait_until(
                lambda: (lambda r: bool(r) and r[0][0] == "待检")(dbq("SELECT status FROM learning_point WHERE id = 1")),
                tries=15)
            sess1 = dbq("SELECT id, status FROM check_session WHERE id = 1")
            verdict("F3 真中止→aborted+待检", bool(lpst) and bool(sess1) and sess1[0][1] == "aborted",
                    f"lp待检={lpst} sess={sess1} loaded={ok3}")
            shot(page, "F3_aborted")

            # ---- F4 复习 ----
            lp8s = dbq("SELECT status FROM learning_point WHERE id = 8")
            lp8m = bool(lp8s) and lp8s[0][0] in ("已掌握", "模糊")
            if lp8m:
                case("F4-review-due lp8", "8")
                dbq("INSERT OR REPLACE INTO review_task (id, user_id, lp_id, due_at, baseline_interval, ai_adjust, status, result, created_at) "
                    "VALUES (2, 1, 8, datetime('now','-1 hour'), '1', 1.0, 'pending', NULL, datetime('now'))", write=True)
                page.goto(f"{BASE}/review")
                page.wait_for_timeout(2500)
                shot(page, "F4_review_due")
                card = page.locator("[data-testid=review-card]")
                done = False
                if card.count():
                    ev("F4_card", n=card.count())
                    for lbl in ["开始复习", "记得", "忘了"]:
                        b = page.locator(f"button:has-text('{lbl}')")
                        if b.count() and b.first.is_enabled():
                            b.first.click()
                            page.wait_for_timeout(6000)
                            break
                r4 = dbq("SELECT status, result, completed_at FROM review_task WHERE lp_id = 8 ORDER BY id DESC LIMIT 1")
                done = bool(r4) and r4[0][0] == "done" and (r4[0][1] in ("kept", "decayed") or r4[0][2] is not None)
                if (not done) and r4 and r4[0][0] != "done" and card.count():
                    for lbl in ["记得", "忘了"]:
                        b = page.locator(f"button:has-text('{lbl}')")
                        if b.count() and b.first.is_enabled():
                            b.first.click()
                            page.wait_for_timeout(6000)
                            break
                    r4 = dbq("SELECT status, result, completed_at FROM review_task WHERE lp_id = 8 ORDER BY id DESC LIMIT 1")
                    done = bool(r4) and r4[0][0] == "done" and (r4[0][1] in ("kept", "decayed") or r4[0][2] is not None)
                verdict("F4 到点复习结果落位 done", done, f"task={r4}")
                shot(page, "F4_review_done")
            else:
                ev("F4_skipped", note=f"lp8={lp8s}")

            ctx.close()
            browser.close()
    finally:
        try:
            EVID.write(json.dumps({"kind": "summary", **SUMMARY}, ensure_ascii=False) + "\n")
            EVID.flush(); EVID.close(); HARL.close()
        except Exception:
            pass
        stop_server()
    print(json.dumps(SUMMARY, ensure_ascii=False))


if __name__ == "__main__":
    main()
