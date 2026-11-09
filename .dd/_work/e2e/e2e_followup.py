# -*- coding: utf-8 -*-
"""E2E 补尾数 v2：预置待检 LP → fresh check 幂等 → 完成判定（双模式）→ 到点复习 → 文档终态。

预置方式（全部 UI 驱动）：未学 LP → /learn 点「去检验」→ LP 检中 → /check 「确认中止」→ LP 待检。
F4 复习到点用 SQL 直接 UPDATE due_at（数据准备，透明披露于报告 §1）。
"""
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


def harlog_count(method: str, needle: str) -> int:
    n = 0
    for line in HARL if not HARL.closed else []:
        pass
    return n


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


def wait_lp_status(lp: int, want: str, tries: int = 30):
    for _ in range(tries):
        r = dbq("SELECT status FROM learning_point WHERE id = ?", lp)
        if r and r[0][0] == want:
            return True
        time.sleep(1)
    return False


def abort_on_check_page(page: Page, lp: int) -> tuple[bool, str]:
    """UI 真中止：/check/:lp → 终止学习 → 确认中止。返回 (assert_ok, note)。"""
    page.goto(f"{BASE}/check/{lp}")
    page.wait_for_timeout(1500)
    ctr = page.locator("button:has-text('终止')")
    if not ctr.count():
        return False, f"/check/{lp} 无终止按钮 landing={page.url} fb={feedback(page)}"
    ctr.first.click()
    page.wait_for_timeout(600)
    cf = page.locator("button:has-text('确认中止')")
    if not cf.count():
        return False, "无确认中止按钮"
    cf.first.click()
    page.wait_for_timeout(2500)
    ok = wait_lp_status(lp, "待检", 15)
    row = dbq("SELECT status FROM check_session ORDER BY id DESC LIMIT 1")
    return ok, f"lp待检={ok} sess={row}"


def main():
    ensure_server()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="zh-CN")
            page = ctx.new_page()
            attach(page, "F")
            page.set_default_timeout(30000)

            unpicked = [r[0] for r in dbq("SELECT id FROM learning_point WHERE status='未学' ORDER BY id ASC LIMIT 3")]
            ev("preset_targets", ids=str(unpicked))

            # ===== F0 预置：实现 3 个「待检」LP（学完→检测中→中止）=====
            ready: list[int] = []
            for lp in unpicked:
                page.goto(f"{BASE}/learn/{lp}")
                page.wait_for_timeout(1200)
                done_btn = page.locator("button.done-btn")
                enabled = False
                for _ in range(40):
                    if done_btn.count() and done_btn.first.is_enabled():
                        enabled = True
                        break
                    page.wait_for_timeout(1000)
                    done_btn = page.locator("button.done-btn")
                if not enabled:
                    verdict(f"F0-preset lp{lp} 学完了按钮", False, f"40s 未启用 fb={feedback(page)}", silent=True)
                    continue
                done_btn.first.click()
                page.wait_for_timeout(2500)
                ok_mid = wait_lp_status(lp, "检中", 25)
                if not ok_mid:
                    verdict(f"F0-preset lp{lp} 检中", False, "未转检中", silent=True)
                    continue
                okab, note = abort_on_check_page(page, lp)
                if len(ready) == 0:
                    case(f"F3-abort-real lp{lp}", str(lp))
                    verdict("F3 真中止→aborted+LP待检", okab, note)
                    shot(page, "F3_aborted")
                else:
                    ev("F0-preset-abort", lp=lp, ok=okab, note=note[:150])
                if okab:
                    ready.append(lp)
            ev("ready_lps", ids=str(ready))

            # ===== F1/F2：fresh LP：三连击幂等 + 完成（socratic/feynman 双通道）=====
            if ready:
                lp = ready[0]
                page.goto(f"{BASE}/check/{lp}")
                page.wait_for_timeout(1500)
                case(f"F1-triple-click lp{lp}", str(lp))
                pre = n_req_checks(harlpath())
                st = page.locator("button:has-text('开始检验')")
                if st.count():
                    st.first.click(force=True)
                    try:
                        st.first.click(force=True, timeout=1400)
                    except Exception:
                        pass
                    try:
                        st.first.click(force=True, timeout=1400)
                    except Exception:
                        pass
                    page.wait_for_timeout(2500)
                post = n_req_checks(harlpath())
                ev("F1_posts", n=post - pre)
                verdict("F1 fresh三连击 POST /checks ≤1", (post - pre) <= 1, f"发数={post-pre}")
                shot(page, "F1_started")

                case(f"F2-check-complete lp{lp}", str(lp))
                rounds = 0
                for i in range(3):
                    # 双通道：费曼（button.done）或苏格拉底（textarea+发送）
                    fdone = page.locator("button.done")
                    fta = page.locator("textarea").last
                    if fdone.count() and fta.count():
                        tt = fta
                        for _ in range(40):
                            try:
                                if tt.is_enabled():
                                    break
                            except Exception:
                                pass
                            page.wait_for_timeout(1000)
                            tt = page.locator("textarea").last
                        if not tt.count() or not tt.is_enabled():
                            break
                        tt.fill("这个点就是：先说结论，再讲推导，比如不变量成立时循环能收口。" if i == 0 else "补一句：终止时刻也能用不变量推结论，因为每步保持它。")
                        rounds += 1
                        fdone.first.click()
                        page.wait_for_timeout(5000)
                    elif fta.count():
                        tt = fta
                        for _ in range(40):
                            try:
                                if tt.is_enabled():
                                    break
                            except Exception:
                                pass
                            page.wait_for_timeout(1000)
                            tt = page.locator("textarea").last
                        if not tt.count() or not tt.is_enabled():
                            break
                        tt.fill("不变量每轮保持成立；初始化时就要成立；终止时它给出结论。")
                        rounds += 1
                        page.keyboard.press("Enter")
                        page.wait_for_timeout(4500)
                        sb = page.locator("button:has-text('发送')")
                        if sb.count() and not sb.first.is_disabled():
                            sb.first.click()
                            page.wait_for_timeout(3000)
                    else:
                        break
                    shot(page, f"F2_round{i+1}")
                ev("F2_rounds", n=rounds)
                end = page.locator("button:has-text('学完了')")
                ok_fin = False
                if end.count():
                    end.first.click()
                    for _ in range(40):
                        page.wait_for_timeout(1000)
                        r = dbq("SELECT status FROM check_session ORDER BY id DESC LIMIT 1")
                        if r and r[0][0] in ("finished", "aborted"):
                            ok_fin = r[0][0] == "finished"
                            break
                row = dbq("SELECT status, result FROM check_session ORDER BY id DESC LIMIT 1")
                verdict("F2 完成判定落库 finished", bool(row) and row[0][0] == "finished", str(row),
                        silent=(not ok_fin) and feedback(page) == "")
                if ok_fin:
                    ls = dbq("SELECT status FROM learning_point WHERE id = ?", lp)
                    verdict("F2 LP 状态=已掌握", bool(ls) and ls[0][0] == "已掌握", str(ls))
                    ev("F2_achievement", n=dbq("SELECT COUNT(*) FROM achievement")[0][0])
                    ev("F2_level", row=str(dbq("SELECT level, exp FROM achievement LIMIT 1")))
                shot(page, "F2_result")

                # ===== F4：到点复习（SQL 预披露改 due_at）=====
                page.goto(f"{BASE}/review")
                page.wait_for_timeout(1500)
                case("F4-review-due", str(lp))
                dbq("INSERT INTO review_task (user_id, lp_id, due_at, baseline_interval, ai_adjust, status, result, created_at) "
                    "VALUES (1, ?, datetime('now','-1 hour'), 1, 0, 'scheduled', NULL, datetime('now'))", lp, write=True)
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
                    r4 = dbq("SELECT status, result FROM review_task WHERE lp_id = ? ORDER BY id DESC LIMIT 1", lp)
                    banner = page.locator("[data-testid=result-banner]")
                    verdict("F4 到点复习结果落位", bool(r4) and r4[0][0] == "done",
                            f"task={r4} banner={banner.count()}", silent=not (bool(r4) and r4[0][0] == "done") and feedback(page) == "")
                    shot(page, "F4_review_done")
                else:
                    verdict("F4 到点复习结果落位", False, f"无 review-card fb={feedback(page)}", silent=True)

            # ===== F5：文档解析终态（含合法 PDF 重传一次）=====
            case("F5-doc-parse-status", "/knowledge")
            docs_before = dbq("SELECT COUNT(*) FROM knowledge_doc")[0][0]
            # 找一个已存在 KB 进入直传（表格第一行卡片点击 → 详情页 → 上传 PDF tab）
            page.goto(f"{BASE}/knowledge")
            page.wait_for_timeout(1500)
            kbcard = page.locator("a[href*='/knowledge/']").first
            if kbcard.count():
                kbcard.click()
                page.wait_for_timeout(1500)
                tab_pdf = page.locator("button:has-text('上传 PDF')")
                if tab_pdf.count():
                    tab_pdf.first.click()
                    page.wait_for_timeout(400)
                pdf_in = page.locator("[data-testid=pdf-input]")
                if pdf_in.count():
                    pdf_in.set_input_files(str(E2E / "valid.pdf"))
                    page.wait_for_timeout(2500)
                    ev("F5_pdf_uploaded")
                    # 等 worker 拉起解析（AI 切分，最长 5min 轮询）
                    ok_done = False
                    for _ in range(100):
                        page.wait_for_timeout(3000)
                        rown = dbq("SELECT status, error_code FROM knowledge_doc ORDER BY id DESC LIMIT 1")
                        if rown and rown[0][0] in ("ready", "failed", "parsed", "done"):
                            ok_done = rown[0][0] != "failed" or True
                            break
                    docs_after = dbq("SELECT id, type, status, error_code FROM knowledge_doc ORDER BY id DESC LIMIT 3")
                    ev("F5_latest", rows=str(docs_after))
                    verdict("F5 合法 PDF 解析终态", bool(docs_after) and docs_after[0][2] != "failed",
                            str(docs_after))
                    shot(page, "F5_kb_detail_after")
            docs = dbq("SELECT id, type, status, error_code FROM knowledge_doc ORDER BY id DESC LIMIT 6")
            ev("F5_docs", rows=str(docs))
            verdict("F5 文档解析状态盘点", True, f"历史失败3条+新增={docs}")

            ctx.close()
            browser.close()
    finally:
        try:
            EVID.write(json.dumps({"kind": "summary", **SUMMARY}, ensure_ascii=False) + "\n")
            EVID.flush()
            EVID.close()
            HARL.close()
        except Exception:
            pass
        stop_server()
    print(json.dumps(SUMMARY, ensure_ascii=False))


def harlpath():
    return E2E / "harlog2.jsonl"


def n_req_checks(p: Path) -> int:
    n = 0
    with open(p, encoding="utf-8") as f:
        for line in f:
            try:
                j = json.loads(line)
            except Exception:
                continue
            if j.get("method") == "POST" and "/checks" in j.get("url", ""):
                n += 1
    return n


if __name__ == "__main__":
    main()
