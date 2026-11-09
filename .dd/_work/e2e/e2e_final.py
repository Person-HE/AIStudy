# -*- coding: utf-8 -*-
"""E2E 终局凑数 v4：fresh LP 幂等三连击 + 双模式应答 + 结束判定 + 续入真中止 + 到点复习。"""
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
HARL = (E2E / "harlog3.jsonl").open("w", encoding="utf-8")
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


def feedback(p: Page) -> str:
    time.sleep(1.0)
    return p.evaluate("""() => {
        const sels = ['.toast','.banner','[role=alert]','[role=dialog]','.error','.offline','.fail','.form-error','.error-banner','.offline-banner'];
        const o = new Set();
        for (const s of sels) for (const el of document.querySelectorAll(s)) {
          const st = getComputedStyle(el);
          if (st.display !== 'none' && el.offsetParent !== null) o.add(el.innerText.trim().slice(0, 200));
        }
        return [...o].join(' | ');
    }""")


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


def wait_session_loaded(p: Page, tries=60):
    """等会话 UI：mode-shell 出现 + 载入骨架消失。"""
    for _ in range(tries):
        try:
            if p.locator(".mode-shell").count() and p.locator("textarea, button.option, .quiz-mode").count():
                return True
        except Exception:
            pass
        p.wait_for_timeout(1000)
    return False


def preset_pending_lp(page: Page) -> int | None:
    """未学 LP → 学习页 → 学完了（去检验）→ 待检。返回 lp id 或 None。"""
    row = dbq("SELECT id FROM learning_point WHERE status='未学' ORDER BY id ASC LIMIT 1")
    if not row:
        return None
    lp = row[0][0]
    page.goto(f"{BASE}/learn/{lp}")
    page.wait_for_timeout(1200)
    db = page.locator("button.done-btn")
    for _ in range(45):
        if db.count() and db.first.is_enabled():
            break
        page.wait_for_timeout(1000)
        db = page.locator("button.done-btn")
    if not (db.count() and db.first.is_enabled()):
        return None
    db.first.click()
    page.wait_for_timeout(2500)
    ok = wait_until(lambda: (lambda r: bool(r) and r[0][0] == "待检")(dbq("SELECT status FROM learning_point WHERE id = ?", lp)), tries=20)
    return lp if ok else None


def answer_one_round(page: Page, s_text: str, f_text: str) -> int:
    """一次作答贡献：quiz 逐题 1 分 / feynman 1 / socratic 1。0=无可用控件。"""
    # 1) quiz：options 按钮
    opts = page.locator("button.option:not([aria-pressed=true])")
    if opts.count():
        opts.first.click()
        page.wait_for_timeout(900)
        return 1
    # 2) feynman：button.done + textarea
    fdone = page.locator("button.done")
    fta = page.locator("textarea").last
    if fdone.count() and fta.count():
        for _ in range(30):
            try:
                if fta.is_enabled() and fta.input_value() == "":
                    break
            except Exception:
                pass
            page.wait_for_timeout(1000)
            fta = page.locator("textarea").last
        if not fta.count() or not fta.is_enabled():
            return 0
        fta.fill(f_text)
        fdone.first.click()
        page.wait_for_timeout(5000)
        return 1
    # 3) socratic：textarea+Enter
    if fta.count():
        for _ in range(30):
            try:
                if fta.is_enabled() and fta.input_value() == "":
                    break
            except Exception:
                pass
            page.wait_for_timeout(1000)
            fta = page.locator("textarea").last
        if not fta.count() or not fta.is_enabled():
            return 0
        fta.fill(s_text)
        page.keyboard.press("Enter")
        page.wait_for_timeout(4500)
        sb = page.locator("button:has-text('发送')")
        if sb.count() and not sb.first.is_disabled():
            sb.first.click()
            page.wait_for_timeout(3000)
        return 1
    return 0


def n_sessions(lp: int) -> int:
    r = dbq("SELECT COUNT(*) FROM check_session WHERE lp_id = ?", lp)
    return r[0][0]


def main():
    ensure_server()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="zh-CN")
            page = ctx.new_page()
            attach(page, "F")
            page.set_default_timeout(30000)

            # ============ F1/F2：fresh 待检 LP ============
            case("F0-preset", "")
            lpA = preset_pending_lp(page)
            verdict("F0 预置 fresh 待检 LP", bool(lpA), f"lp={lpA}", silent=(lpA is None))
            ev("lpA", v=lpA)
            if lpA:
                page.goto(f"{BASE}/check/{lpA}")
                page.wait_for_timeout(1500)
                case(f"F1-triple-click lp{lpA}", str(lpA))
                pre = n_sessions(lpA)
                st = page.locator("button:has-text('开始检验'), button:has-text('继续检验')")
                if st.count():
                    st.first.click(force=True)
                    try:
                        st.first.click(force=True, timeout=1200)
                    except Exception:
                        pass
                    try:
                        st.first.click(force=True, timeout=1200)
                    except Exception:
                        pass
                    page.wait_for_timeout(1500)
                loaded = wait_session_loaded(page, 60)
                post = n_sessions(lpA)
                ev("F1_sessions_delta", n=post - pre)
                verdict("F1 三连击会话数增量≤1", (post - pre) <= 1, f"Δsessions={post-pre} loaded={loaded}",
                        silent=(post - pre) > 1 and feedback(page) == "")
                shot(page, "F1_started")
                ev("F1_session_row", row=str(dbq("SELECT id, lp_id, mode, status FROM check_session WHERE lp_id = ?", lpA)))

                if loaded:
                    case(f"F2-check-complete lp{lpA}", str(lpA))
                    rounds = 0
                    for i in range(6):
                        got = answer_one_round(
                            page,
                            "不变量每轮保持成立；初始化时就要成立；终止时给出结论。",
                            "先立结论再验证：不变量成立时循环每步收口，终止时直接推结论。",
                        )
                        if got == 0:
                            break
                        rounds += 1
                        shot(page, f"F2_round{i+1}")
                    ev("F2_rounds", n=rounds)
                    end = page.locator("button.cta.end, button:has-text('结束检验'), button:has-text('学完了')")
                    ok_fin = False
                    if end.count():
                        end.first.click()
                        sess_id = dbq("SELECT id FROM check_session WHERE lp_id = ? ORDER BY id DESC LIMIT 1", lpA)[0][0]
                        ok_fin = wait_until(
                            lambda: (lambda r: bool(r) and r[0][0] == "finished")(
                                dbq("SELECT status FROM check_session WHERE id = ?", sess_id)),
                            tries=40)
                    sess = dbq("SELECT mode, status FROM check_session WHERE lp_id = ? ORDER BY id DESC LIMIT 1", lpA)
                    verdict("F2 完成判定落库 finished", bool(sess) and sess[0][1] == "finished", str(sess),
                            silent=(not ok_fin) and feedback(page) == "")
                    if ok_fin:
                        ls = dbq("SELECT status FROM learning_point WHERE id = ?", lpA)
                        verdict("F2 LP 终态(非检中)", bool(ls) and ls[0][0] in ("已掌握", "模糊", "待检"), str(ls))
                        ev("F2_achievement", n=dbq("SELECT COUNT(*) FROM achievement")[0][0])
                        ev("F2_level", row=str(dbq("SELECT level, exp FROM achievement LIMIT 1")))
                    shot(page, "F2_result")
                else:
                    ev("F2_skipped", note="会话未载入")

                # ============ F3：另一检中 LP 续入→真中止 ============
                cand = dbq("SELECT c.lp_id FROM check_session c JOIN learning_point l ON l.id=c.lp_id "
                           "WHERE c.status='running' AND l.status='检中' AND c.lp_id <> ? ORDER BY c.lp_id ASC",
                           lpA)
                if cand:
                    lpB = cand[0][0]
                    case(f"F3-abort-resume lp{lpB}", str(lpB))
                    page.goto(f"{BASE}/check/{lpB}")
                    page.wait_for_timeout(1500)
                    rb = page.locator("button:has-text('继续检验'), button:has-text('开始检验')")
                    if rb.count():
                        rb.first.click()
                    ok_load = wait_session_loaded(page, 60)
                    ab = page.locator("button:has-text('中止检验')")
                    ok_f3 = False
                    if ab.count():
                        ab.first.click()
                        page.wait_for_timeout(700)
                        shot(page, "F3_abort_dialog")
                        cf = page.locator("button:has-text('确认中止')")
                        if cf.count():
                            cf.first.click()
                            page.wait_for_timeout(2500)
                            ev("F3_confirmed")
                    lpstatus = wait_until(
                        lambda: (lambda r: bool(r) and r[0][0] == "待检")(dbq("SELECT status FROM learning_point WHERE id = ?", lpB)),
                        tries=15)
                    sessb = dbq("SELECT id, status FROM check_session WHERE lp_id = ? ORDER BY id DESC LIMIT 1", lpB)
                    verdict("F3 真中止→aborted+待检", bool(lpstatus) and bool(sessb) and sessb[0][1] == "aborted",
                            f"lp待检={lpstatus} sess={sessb}")
                    shot(page, "F3_aborted")
                else:
                    ev("F3_skipped", note="无可续入检中会话")

                # ============ F4：到点复习（SQL 预披露改 due；UI 完成） ============
                page.goto(f"{BASE}/review")
                page.wait_for_timeout(1500)
                case("F4-review-due", str(lpA))
                dbq("INSERT INTO review_task (user_id, lp_id, due_at, baseline_interval, ai_adjust, status, result, created_at) "
                    "VALUES (1, ?, datetime('now','-1 hour'), '1', 1.0, 'pending', NULL, datetime('now'))", lpA, write=True)
                page.reload()
                page.wait_for_timeout(2500)
                shot(page, "F4_review_due")
                card = page.locator("[data-testid=review-card]")
                if card.count():
                    ev("F4_card", n=card.count())
                    for lbl in ["开始复习", "记得", "忘了"]:
                        b = page.locator(f"button:has-text('{lbl}')")
                        if b.count() and b.first.is_enabled():
                            b.first.click()
                            page.wait_for_timeout(6000)
                            break
                    r4 = dbq("SELECT status, result, completed_at FROM review_task WHERE lp_id = ? ORDER BY id DESC LIMIT 1", lpA)
                    verdict("F4 到点复习结果落位(done)",
                            bool(r4) and r4[0][0] == "done" and (r4[0][1] in ("kept", "decayed") or r4[0][2] is not None),
                            f"task={r4}")
                    shot(page, "F4_review_done")
                else:
                    verdict("F4 到点复习结果落位(done)", False, f"无 review-card fb={feedback(page)}", silent=True)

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
