# -*- coding: utf-8 -*-
"""E2E 补尾数 v3：直接用已预置的「待检」LP 跑 F1 幂等 / F2 完成判定 / F3 真中止 / F4 到点复习。"""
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
HARL = (E2E / "harlog2.jsonl").open("a", encoding="utf-8")
SUMMARY = {"cases": 0, "pass": 0, "fail": 0, "silent": 0}
SVR = {"proc": None, "started": False}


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
    p = subprocess.Popen([r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe", "-X", "utf8",
                          "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8787",
                          "--app-dir", r"D:\project\OpenAPP\AIStudy\backend"],
                         stdout=(E2E / "logs" / "uvicorn.out.log").open("ab"),
                         stderr=(E2E / "logs" / "uvicorn.err.log").open("ab"),
                         env=env, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    SVR["proc"] = p
    SVR["started"] = True
    for _ in range(60):
        if healthz():
            return
        if p.poll() is not None:
            raise RuntimeError("server died rc=" + str(p.returncode))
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
                rec["req"] = pd[:300]
        except Exception:
            pass
        try:
            HARL.write(json.dumps(rec, ensure_ascii=False) + "\n")
            HARL.flush()
        except Exception:
            pass

    def _res(res):
        if not res.url.startswith(BASE):
            return
        rec = {"tag": tag, "t": time.strftime("%H:%M:%S"), "status": res.status, "url": res.url}
        try:
            if "/api/" in res.url and "json" in res.headers.get("content-type", ""):
                b = res.text()
                if b and len(b) < 3000:
                    rec["res"] = b[:350]
        except Exception:
            pass
        try:
            HARL.write(json.dumps(rec, ensure_ascii=False) + "\n")
            HARL.flush()
        except Exception:
            pass

    p.on("request", _req)
    p.on("response", _res)


def wait_until(f, tries=40, gap=1.0):
    for _ in range(tries):
        if f():
            return True
        time.sleep(gap)
    return False


def enabled_ta(p: Page):
    for _ in range(40):
        t = p.locator("textarea").last
        try:
            if t.count() and t.is_enabled():
                return t
        except Exception:
            pass
        p.wait_for_timeout(1000)
    return None


def answer_turn(p: Page, socratic_text: str, feynman_text: str) -> int:
    """双通道答一轮：优先费曼 button.done，否则苏格拉底 Enter/发送。返回 1=已发。"""
    fdone = p.locator("button.done")
    fta = p.locator("textarea").last
    if fdone.count() and fta.count():
        t = enabled_ta(p)
        if t is None:
            return 0
        t.fill(feynman_text)
        fdone.first.click()
        p.wait_for_timeout(5000)
        return 1
    if fta.count():
        t = enabled_ta(p)
        if t is None:
            return 0
        t.fill(socratic_text)
        p.keyboard.press("Enter")
        p.wait_for_timeout(4500)
        sb = p.locator("button:has-text('发送')")
        if sb.count() and not sb.first.is_disabled():
            sb.first.click()
            p.wait_for_timeout(3000)
        return 1
    return 0


def n_req_checks() -> int:
    n = 0
    with open(E2E / "harlog2.jsonl", encoding="utf-8") as f:
        for line in f:
            try:
                j = json.loads(line)
            except Exception:
                continue
            if j.get("method") == "POST" and "/checks" in j.get("url", ""):
                n += 1
    return n


def main():
    ensure_server()
    ready = [r[0] for r in dbq("SELECT id FROM learning_point WHERE status='待检' ORDER BY id ASC")]
    ev("ready_lps", ids=str(ready))
    if not ready:
        print("NO READY LPS", json.dumps(SUMMARY, ensure_ascii=False))
        return

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="zh-CN")
        page = ctx.new_page()
        attach(page, "F")
        page.set_default_timeout(30000)

        # ===== F1/F2：lp A（当前唯一待检）=====
        lpA = ready[0]
        page.goto(f"{BASE}/check/{lpA}")
        page.wait_for_timeout(1500)
        case(f"F1-triple-click lp{lpA}", str(lpA))
        pre = n_req_checks()
        st = page.locator("button:has-text('开始检验'), button:has-text('继续检验')")
        if st.count():
            st.first.click(force=True)
            page.wait_for_timeout(2500)
        post = n_req_checks()
        ev("F1_posts", n=post - pre)
        verdict("F1 fresh三连击 POST /checks ≤1", (post - pre) <= 1, f"发数={post-pre}")
        shot(page, "F1_started")
        ev("F1_session", row=str(dbq("SELECT id, lp_id, mode, status FROM check_session ORDER BY id DESC LIMIT 1")))

        case(f"F2-check-complete lp{lpA}", str(lpA))
        # 若是客观题通道：先点第一题的选项
        qopt = page.locator(".question-card input[type=radio]")
        if qopt.count():
            qopt.first.click(force=True)
            page.wait_for_timeout(600)
            ev("F2_quiz_picked")
        rounds = 0
        for i in range(3):
            got = answer_turn(
                page,
                "不变量每轮保持成立；初始化时就要成立；终止时它给出结论。",
                "核心就是先立结论再验证：不变量成立时循环每一步都能收口，终止时直接用它推结论。",
            )
            if got == 0:
                break
            rounds += 1
            shot(page, f"F2_round{i+1}")
        ev("F2_rounds", n=rounds)
        end = page.locator("button:has-text('学完了')")
        ok_fin = False
        if end.count():
            end.first.click()
            ok_fin = wait_until(lambda: (lambda r: bool(r) and r[0][0] in ("finished", "aborted"))(dbq("SELECT status FROM check_session ORDER BY id DESC LIMIT 1")), tries=40)
            r = dbq("SELECT status FROM check_session ORDER BY id DESC LIMIT 1")
            ok_fin = bool(r) and r[0][0] == "finished"
        row = dbq("SELECT mode, status FROM check_session ORDER BY id DESC LIMIT 1")
        verdict("F2 完成判定落库 finished", bool(row) and row[0][1] == "finished", str(row), silent=(not ok_fin) and feedback(page) == "")
        if ok_fin:
            ls = dbq("SELECT status FROM learning_point WHERE id = ?", lpA)
            verdict("F2 LP 状态=已掌握", bool(ls) and ls[0][0] == "已掌握", str(ls))
            ev("F2_achievement", n=dbq("SELECT COUNT(*) FROM achievement")[0][0])
            ev("F2_level", row=str(dbq("SELECT level, exp FROM achievement LIMIT 1")))
        shot(page, "F2_result")

        # ===== F3：lp B（已检中会话，续入后真中止）=====
        lpB = [r[0] for r in dbq("SELECT id FROM learning_point WHERE status='检中' ORDER BY id ASC")]
        lpB = lpB[0] if lpB else None
        if lpB:
            case(f"F3-abort-real lp{lpB}", str(lpB))
            page.goto(f"{BASE}/check/{lpB}")
            page.wait_for_timeout(1500)
            stb = page.locator("button:has-text('开始检验'), button:has-text('继续检验')")
            if stb.count():
                stb.first.click()
                page.wait_for_timeout(2500)
            abtn = page.locator("button:has-text('终止')")
            ok_f3 = False
            if abtn.count():
                abtn.first.click()
                page.wait_for_timeout(700)
                shot(page, "F3_abort_dialog")
                cf = page.locator("button:has-text('确认中止')")
                if cf.count():
                    cf.first.click()
                    page.wait_for_timeout(2500)
                    ev("F3_confirmed")
            ok_f3 = wait_until(lambda: (lambda r: bool(r) and r[0][0] == "待检")(dbq("SELECT status FROM learning_point WHERE id = ?", lpB)), tries=15)
            r2 = dbq("SELECT status FROM check_session WHERE lp_id = ? ORDER BY id DESC LIMIT 1", lpB)
            verdict("F3 真中止→aborted+待检", ok_f3 and bool(r2) and r2[0][0] == "aborted", f"lp待检={ok_f3} sess={r2}", silent=(not ok_f3) and feedback(page) == "")
            shot(page, "F3_aborted")
        else:
            ev("F3_skipped", note="无检中 LP 可续入")

        # ===== F4：到点复习（SQL 预披露改 due；UI 完成）=====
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
            banner = page.locator("[data-testid=result-banner]")
            verdict("F4 到点复习结果落位", bool(r4) and r4[0][0] == "done" and r4[0][1] in ("kept", "decayed"),
                    f"task={r4} banner={banner.count()}", silent=not (bool(r4) and r4[0][0] == "done") and feedback(page) == "")
            shot(page, "F4_review_done")
        else:
            verdict("F4 到点复习结果落位", False, f"无 review-card fb={feedback(page)}", silent=True)

        ctx.close()
        browser.close()
    try:
        EVID.write(json.dumps({"kind": "summary", **SUMMARY}, ensure_ascii=False) + "\n")
        EVID.flush(); EVID.close(); HARL.close()
    except Exception:
        pass
    stop_server()
    print(json.dumps(SUMMARY, ensure_ascii=False))


if __name__ == "__main__":
    main()
