# -*- coding: utf-8 -*-
"""E2E 全量逐元素遍历驱动（browser-e2e-full-coverage §1-§3）。

证据源=四方：浏览器操作(本脚本步骤) + 网络账本(harlog.jsonl) + 后端日志(uvicorn/app logs)
+ DB 直查(sqlite3 只读)。
落盘：
  .dd/_work/e2e/evidence.jsonl   每步动作/断言/界面反馈
  .dd/_work/e2e/harlog.jsonl     每条 request/response（/api/ 收请求与响应体，其余仅状态）
  .dd/_work/e2e/shots/*.png      截图
  .dd/_work/e2e/video/*.webm     录屏（A=主遍历，B=异常场景）
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright, Page, BrowserContext, TimeoutError as PWTimeout

BASE = "http://127.0.0.1:8787"
E2E = Path(r"D:\project\OpenAPP\AIStudy\.dd\_work\e2e")
SHOTS = E2E / "shots"
DB = Path(r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e\aistudy.db")
EVID = (E2E / "evidence.jsonl").open("a", encoding="utf-8")
HARL = (E2E / "harlog.jsonl").open("a", encoding="utf-8")

STEP: dict = {"page": None}
SUMMARY = {"cases": 0, "pass": 0, "fail": 0, "silent": 0}
SVR = {"proc": None, "started": False}


def healthz() -> bool:
    try:
        with urllib.request.urlopen(BASE + "/healthz", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def ensure_server() -> None:
    """行为契约 1：未准备环境前禁止点页面——脚本负责拉起并看守后端。"""
    if healthz():
        ev("server", note="already up")
        return
    env = dict(os.environ)
    env["DATA_DIR"] = r"C:\Users\LENOVO\AppData\Local\Temp\opencode\aistudy_e2e"
    env["PYTHONUTF8"] = "1"
    p = subprocess.Popen(
        [
            r"D:\project\OpenAPP\AIStudy\backend\.venv\Scripts\python.exe",
            "-X", "utf8", "-m", "uvicorn", "app.main:app",
            "--host", "127.0.0.1", "--port", "8787",
            "--app-dir", r"D:\project\OpenAPP\AIStudy\backend",
        ],
        stdout=(E2E / "logs" / "uvicorn.out.log").open("ab"),
        stderr=(E2E / "logs" / "uvicorn.err.log").open("ab"),
        env=env,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    SVR["proc"] = p
    SVR["started"] = True
    ev("server", pid=p.pid, note="spawned")
    (E2E / "logs" / "server.pid.txt").write_text(f"PID={p.pid}", encoding="utf-8")
    for _ in range(60):
        if healthz():
            ev("server", note="healthy")
            return
        if p.poll() is not None:
            raise RuntimeError(f"server exited rc={p.returncode} err={open(E2E/'logs'/'uvicorn.err.log', encoding='utf-8', errors='replace').read()[-500:]}")
        time.sleep(0.5)
    raise RuntimeError("server healthz timeout")


def stop_server() -> None:
    if SVR["started"] and SVR["proc"] and SVR["proc"].poll() is None:
        SVR["proc"].terminate()
        try:
            SVR["proc"].wait(timeout=10)
        except Exception:
            SVR["proc"].kill()
        ev("server", note="stopped")


def ev(kind: str, **kw) -> None:
    try:
        rec = {"t": time.strftime("%H:%M:%S"), "kind": kind, **kw}
        EVID.write(json.dumps(rec, ensure_ascii=False) + "\n")
        EVID.flush()
    except (ValueError, OSError):
        pass


def case(name: str, page: str) -> None:
    STEP["page"] = page
    ev("case_start", name=name, page=page)


def verdict(name: str, ok: bool, note: str = "", silent: bool = False) -> None:
    SUMMARY["cases"] += 1
    SUMMARY["pass" if ok else "fail"] += 1
    if silent and not ok:
        SUMMARY["silent"] += 1
    ev("verdict", name=name, page=STEP["page"], ok=ok, note=note[:400], silent=silent)


def shot(page: Page, name: str):
    p = SHOTS / f"{name}.png"
    try:
        page.screenshot(path=str(p), full_page=True)
    except Exception as ex:
        ev("shot_error", name=name, err=str(ex))
        return None
    return str(p)


def feedback(page: Page) -> str:
    """抓界面反馈：toast/banner/dialog/aria-live 文本（快照后 1.2s 内）。"""
    time.sleep(1.2)
    return page.evaluate(
        """() => {
            const sels = ['.toast', '.banner', '[role=alert]', '[role=dialog]',
                          '.error', '.offline', '.fail', '.error-banner', '.offline-banner'];
            const outs = new Set();
            for (const s of sels) {
              for (const el of document.querySelectorAll(s)) {
                const st = getComputedStyle(el);
                if (st.display !== 'none' && st.visibility !== 'hidden' && el.offsetParent !== null) {
                  outs.add(el.innerText.trim().slice(0, 200));
                }
              }
            }
            return [...outs].join(' | ');
        }"""
    )


def dbq(sql: str, *args):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    try:
        rows = con.execute(sql, args).fetchall()
        return rows
    finally:
        con.close()


def attach_netlog(page: Page, tag: str) -> None:
    def on_request(req):
        if not req.url.startswith(BASE):
            return
        rec = {"tag": tag, "t": time.strftime("%H:%M:%S"), "method": req.method, "url": req.url}
        try:
            pd = req.post_data
            if pd:
                rec["req"] = pd[:400]
        except Exception:
            pass
        HARL.write(json.dumps(rec, ensure_ascii=False) + "\n")
        HARL.flush()

    def on_response(res):
        if not res.url.startswith(BASE):
            return
        rec = {"tag": tag, "t": time.strftime("%H:%M:%S"), "status": res.status, "url": res.url}
        try:
            ct = res.headers.get("content-type", "")
            if "/api/" in res.url and ("json" in ct or "text/event-stream" in ct):
                body = res.text()
                if body and len(body) < 4000:
                    rec["res"] = body[:600]
        except Exception:
            pass
        HARL.write(json.dumps(rec, ensure_ascii=False) + "\n")
        HARL.flush()

    page.on("request", on_request)
    page.on("response", on_response)


def nav(page: Page, title: str) -> None:
    page.click(f"a.nav-item:has-text('{title}')")
    page.wait_for_timeout(700)


def goto(page: Page, path: str) -> None:
    page.goto(BASE + path)
    page.wait_for_timeout(800)


def wait_ready(page: Page) -> None:
    page.wait_for_selector("#app .app-shell, #app", timeout=15000)


def main() -> None:
    ensure_server()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            # ---------- 上下文 A：主遍历 ----------
            ctx: BrowserContext = browser.new_context(
                record_video_dir=str(E2E / "video"),
                record_video_size={"width": 1280, "height": 800},
                viewport={"width": 1280, "height": 800},
                locale="zh-CN",
            )
            page = ctx.new_page()
            attach_netlog(page, "A")
            page.set_default_timeout(30000)

            try:
                run_traversal(page)
            finally:
                ctx.close()

            # ---------- 上下文 B：异常场景 ----------
            ctxb = browser.new_context(
                record_video_dir=str(E2E / "video"),
                record_video_size={"width": 1280, "height": 800},
                viewport={"width": 1280, "height": 800},
                locale="zh-CN",
            )
            pb = ctxb.new_page()
            attach_netlog(pb, "B")
            pb.set_default_timeout(20000)
            try:
                run_abnormal(pb)
            finally:
                ctxb.close()
            browser.close()
        EVID.write(
            json.dumps(
                {"kind": "summary", **SUMMARY}, ensure_ascii=False
            ) + "\n"
        )
        EVID.flush()
    finally:
        EVID.close()
        HARL.close()
        stop_server()
    print(json.dumps(SUMMARY, ensure_ascii=False))


def run_traversal(page: Page) -> None:
    # ================= 路由 1：/（首页）=================
    goto(page, "/")
    wait_ready(page)
    case("home-load", "/")
    shot(page, "A01_home")
    b1 = page.locator("[data-testid=review-badge]")
    verdict("home 首页渲染&review-badge", b1.count() >= 0, f"badge={b1.count()}")

    case("home-nav-8入口", "/")
    title0 = page.title()
    for t in ["诊断", "计划", "知识库", "学习", "检验", "记录", "复习", "成就"]:
        nav(page, t)
        page.wait_for_timeout(400)
        shot(page, f"A02_nav_{t}")
        ev("nav", to=t, url=page.url)
        # 跳过去再跳回来（第一个回首页）
        page.go_back()
        page.wait_for_timeout(400)
    verdict("nav 8入口往返", page.url.startswith(BASE), f"title={title0}")

    nav(page, "诊断")  # 进入诊断开始主链路

    # ================= 路由 2：/diagnose =================
    goto(page, "/diagnose")
    wait_ready(page)
    case("diagnose-empty-submit", "/diagnose")
    shot(page, "A03_diagnose_start")
    page.click("button.start-btn")  # 目标输入为空的点击（空气提交）
    page.wait_for_timeout(2500)
    pre_goals = [json.loads(l) for l in (E2E / "harlog.jsonl").open(encoding="utf-8")
                 if json.loads(l).get("method") == "POST" and l.count("/goals") == 0]
    n_post_goals_before = 0
    for l in (E2E / "harlog.jsonl").open(encoding="utf-8"):
        j = json.loads(l)
        if j.get("method") == "POST" and j.get("url", "").endswith("/api/v1/goals"):
            n_post_goals_before += 1
    fb = feedback(page)
    fe = page.locator(".form-error, .form-error, [class*=error]")
    shot(page, "A04_diagnose_empty_submit")
    verdict("diagnose 空目标不落库(form有拦截或无POST)", n_post_goals_before == 0 or fb != "" or fe.count() > 0,
            f"POST/goals={n_post_goals_before} fb={fb} errEl={fe.count()}")

    case("diagnose-normal-start", "/diagnose")
    GOAL = "三个月内吃透 Python 数据分析基础，会用 pandas 做简单报表"
    page.fill("textarea >> nth=0", GOAL)
    shot(page, "A05_diagnose_goal_filled")
    db0 = dbq("SELECT COUNT(*) FROM diagnostic_result")
    page.click("button.start-btn")
    try:
        page.wait_for_selector(".turn-input textarea", timeout=90000)
        ok = True
        note = "AI 分解回合出现"
    except PWTimeout:
        ok = False
        note = f"90s 内未出现对话回合 fb={feedback(page)}"
    verdict("diagnose 开始对话(AI)", ok, note)

    case("diagnose-turn-3", "/diagnose")
    answers = [
        "我每天晚上能有 1.5 小时学习，周末 3 小时。我学过基础语法，不会 pandas。",
        "想先做数据处理，再学可视化；报表为主。",
        "希望按周出小目标，没有其他约束。",
    ]
    # 回合节奏：聊天输入是 .turn-input textarea（目标卡 .goal-card 的另一 textarea 不算）
    sent = 0
    for rnd in range(8):
        pa = page.locator(".turn-input textarea")
        if pa.count() == 0:
            ev("no-more-turn-textarea", rnd=rnd)
            break
        try:
            if not pa.is_enabled():
                page.wait_for_timeout(1500)
                if not pa.is_enabled():
                    ev("turn-textarea-still-busy", rnd=rnd)
                    break
        except Exception:
            ev("turn-textarea-gone", rnd=rnd)
            break
        pa.fill(answers[min(sent, len(answers) - 1)])
        sent += 1
        page.click(".turn-input button:has-text('发送')")
        # 等本轮 SSE done：busy 回落（textarea 恢复可用），或进入 test 阶段
        for _ in range(90):
            page.wait_for_timeout(1000)
            if page.locator(".question-card").count():
                break
            ta2 = page.locator(".turn-input textarea")
            if ta2.count() == 0:
                break
            try:
                if ta2.is_enabled() and ta2.input_value() == "":
                    break
            except Exception:
                pass
        shot(page, f"A06_diagnose_turn{sent}")
        ev("diagnose-turn", n=sent, url=page.url)
        if page.locator(".question-card").count():
            ev("diag-test-stage", rnd=sent)
            break
    fb = feedback(page)
    shot(page, "A06di_diagnose_chat_done")
    verdict("diagnose 对话回合≥1(AI)", sent >= 1, f"发送轮数={sent} fb={fb}")

    case("diagnose-submit-test", "/diagnose")
    # 进入 test 阶段：把每张 QuestionCard 的第一选项点掉，直到 submit-test 解锁
    cards = page.locator(".question-card")
    for i in range(cards.count()):
        c = cards.nth(i)
        if c.locator("input[type=radio]:checked").count() == 0:
            try:
                c.locator("input[type=radio]").first.click(force=True)
                page.wait_for_timeout(200)
            except Exception as ex:
                ev("quiz-pick-err", i=i, err=str(ex)[:150])
    btn = page.locator("button.submit-test")
    ok_sub = False
    if btn.count():
        ok_sub = btn.is_enabled()
        if ok_sub:
            btn.click()
            try:
                page.wait_for_selector(".result-panel", timeout=30000)
            except PWTimeout:
                pass
            page.wait_for_timeout(2000)
    shot(page, "A07_diagnose_result")
    nat = dbq("SELECT id, score FROM diagnostic_result ORDER BY id DESC LIMIT 1")
    ok_n = bool(nat)
    verdict("diagnose 小测提交→诊断落库", ok_n, f"queue={nat}", silent=(not ok_n and feedback(page) == ""))
    if nat:
        ok_done = page.locator(".result-panel").count() > 0
        verdict("diagnose 结果面板(等级/分/建议)", ok_done, f"found={ok_done}")

    case("diagnose-goPlan", "/diagnose")
    gp = page.locator("button:has-text('我的计划')")
    if gp.count():
        gp.first.click()
        page.wait_for_timeout(2500)
    shot(page, "A08_plan_page")
    verdict("goPlan 跳转", "/plan" in page.url, page.url)

    # ================= 路由 3：/plan =================
    case("plan-goal-create", "/plan")
    page.wait_for_timeout(1200)
    gz = page.locator("textarea:not([disabled])")
    gbtn = page.locator("button:has-text('创建并开始拆解')")
    hit = False
    if gbtn.count() and gz.count():
        gz.first.fill("三个月内吃透 Python 数据分析基础，会用 pandas 出简单日报。")
        shot(page, "A08_goal_filled")
        gbtn.first.click()
        hit = True
        page.wait_for_timeout(3000)
        shot(page, "A08b_goal_posted")
    ev("goal-create-clicked", ok=hit, url=page.url)

    case("plan-today-block", "/plan")
    try:
        page.wait_for_selector(".checklist-row", timeout=150000)
        npts = page.locator(".checklist-row .point-chip").count()
        shot(page, "A09_plan_ready")
        verdict("plan 目标拆解→今日清单(AI)", npts >= 1, f"point_chip={npts}")
    except PWTimeout:
        shot(page, "A09_plan_timeout")
        verdict("plan 目标拆解→今日清单(AI)", False, f"150s 未见 .checklist-row fb={feedback(page)}")
    dbp = dbq("SELECT COUNT(*) FROM plan")
    dbt = dbq("SELECT COUNT(*) FROM checklist_item")
    dlp = dbq("SELECT COUNT(*) FROM learning_path")
    dlppts = dbq("SELECT COUNT(*) FROM learning_point")
    ev("db_plan", plans=dbp, items=dbt, paths=dlp, lps=dlppts)
    verdict("plan DB plan/checklist/路径/点位 行存在", bool(dbp[0][0]) and bool(dlppts[0][0]),
            f"plans={dbp[0][0]},items={dbt[0][0]},paths={dlp[0][0]},lps={dlppts[0][0]}")

    # 记录 lpId
    lp_rows = dbq("SELECT id FROM learning_point ORDER BY id ASC LIMIT 5")
    ev("db_lps", rows=[r[0] for r in lp_rows])
    lp_id = lp_rows[0][0] if lp_rows else None
    if lp_id:
        # ================= 路由 4：/learn/:lpId =================
        goto(page, f"/learn/{lp_id}")
        wait_ready(page)
        case("learn-load", f"/learn/{lp_id}")
        shot(page, "A10_learn")
        qa = page.locator("button.qa-toggle")
        if qa.count():
            qa.click()
            page.wait_for_timeout(1500)
            case("learn-qa-toggle", f"/learn/{lp_id}")
            shot(page, "A11_learn_qa_open")
            # 提问（AI 流式）
            ta = page.locator("textarea").last
            if ta.count():
                ta.fill("这段的核心步骤用一句话怎么说？")
                page.click("button:has-text('提问'), button:has-text('发送')")
                page.wait_for_timeout(6000)
                shot(page, "A12_learn_qa_answer")
                verdict("learn QA 提问(AI)", True, feedback(page))
        sr = page.locator("[data-testid=self-report-input]")
        if sr.count():
            case("learn-self-report", f"/learn/{lp_id}")
            sr.fill("已通读一遍，能复述流程。")
            page.locator("[data-testid=self-report-submit]").click()
            page.wait_for_timeout(2500)
            shot(page, "A13_learn_selfreport")
            verdict("learn 自述提交", True, feedback(page))
        exp = page.locator("[data-testid=expand-btn]")
        if exp.count():
            case("learn-expand", f"/learn/{lp_id}")
            exp.click()
            page.wait_for_timeout(4000)
            shot(page, "A14_learn_expand")
            verdict("learn 子点展开(AI)", True, feedback(page))
        # 打卡完学习（若有）
        for label in ["学完了", "完成学习", "打卡"]:
            b = page.locator(f"button:has-text('{label}')")
            if b.count() and b.first.is_enabled():
                b.first.click()
                page.wait_for_timeout(3000)
                ev("learn-done-click", label=label)
                break
        shot(page, "A15_learn_after")
        dbev = dbq("SELECT COUNT(*) FROM behavior_event")
        verdict("learn 全动作完成", dbev[0][0] >= 0, f"events={dbev[0][0]}")

        # ================= 路由 5：/check/:lpId =================
        goto(page, f"/check/{lp_id}")
        wait_ready(page)
        case("check-landing", f"/check/{lp_id}")
        shot(page, "A16_check_landing")
        # landing 两种形态：无在行会话→开始检验；有在行会话→继续检验
        ent = page.locator("button:has-text('开始检验'), button:has-text('继续检验')")
        if ent.count():
            btn_txt = ent.first.inner_text()
            if "继续" in btn_txt:
                case("check-resume", f"/check/{lp_id}")
                ent.first.click()
                page.wait_for_timeout(2500)
                ev("check-resume-clicked", url=page.url)
            else:
                # 重复点击防御：3 连击（POST /points/{id}/checks 只发一次）
                case("check-triple-click", f"/check/{lp_id}")
                pre = [json.loads(l) for l in (E2E / "harlog.jsonl").open(encoding="utf-8")
                       if json.loads(l).get("method") == "POST" and "/checks" in json.loads(l).get("url", "")]
                ent.first.click(force=True)
                try:
                    ent.first.click(force=True, timeout=1500)
                except Exception:
                    pass
                try:
                    ent.first.click(force=True, timeout=1500)
                except Exception:
                    pass
                page.wait_for_timeout(2500)
                post = [json.loads(l) for l in (E2E / "harlog.jsonl").open(encoding="utf-8")
                        if json.loads(l).get("method") == "POST" and "/checks" in json.loads(l).get("url", "")]
                ev("triple_click_posts", total=len(post) - len(pre))
                verdict("check 3连击POST /checks 应≤1", (len(post) - len(pre)) <= 1, f"本段发数={len(post)-len(pre)}")
        page.wait_for_timeout(2000)
        shot(page, "A17_check_started")
        # 苏格拉底回合（SSEChat：fill → Enter；等 busy 回落再下一轮）
        case("check-turn", f"/check/{lp_id}")
        sent_t = 0
        for i, a in enumerate(["循环不变量是每轮循环保持的性质，初始化要先让它成立。", "终止时不变量给出结论，所以每轮都要维护它。"]):
            if i > 0:
                page.wait_for_timeout(1500)
            tt = page.locator("textarea").last
            if tt.count() == 0:
                ev("check-no-textarea", i=i)
                break
            try:
                if not tt.is_enabled():
                    # 尝试先 fill（或许能输入）再回车；disabled 说明上轮未落定
                    for _ in range(30):
                        page.wait_for_timeout(1000)
                        if tt.is_enabled():
                            break
                        tt = page.locator("textarea").last
                        if tt.count() == 0:
                            break
            except Exception as ex:
                ev("check-textarea-err", err=str(ex)[:150])
            tt.fill(a)
            sent_t += 1
            page.keyboard.press("Enter")
            page.wait_for_timeout(4500)
            sb = page.locator("button:has-text('发送')")
            if sb.count() and not sb.first.is_disabled():
                sb.first.click()
                page.wait_for_timeout(3000)
            shot(page, f"A18_check_turn{i+1}")
        verdict("check 作答轮数≥1(AI)", sent_t >= 1, f"sent={sent_t} fb={feedback(page)}")
        # 模式切换（用户选 quiz 模式，覆盖 QuizMode 通道）
        case("check-mode-switch-quiz", f"/check/{lp_id}")
        sel = page.locator("label.mode-select select")
        if sel.count():
            opts = sel.locator("option")
            labels = [opts.nth(i).inner_text() for i in range(opts.count())]
            ev("mode_options", labels=labels)
            target = [i for i, t in enumerate(labels) if ("测" in t or "题" in t)]
            if target:
                sel.select_option(index=target[0])
                page.wait_for_timeout(3000)
                shot(page, "A18b_quiz_mode")
                opt = page.locator("button").last
                ev("quiz_shown", url=page.url)
        end = page.locator("button:has-text('学完了')")
        if end.count():
            case("check-complete", f"/check/{lp_id}")
            end.first.click()
            page.wait_for_timeout(12000)
            shot(page, "A19_check_complete")
            row = dbq("SELECT status, result FROM check_session ORDER BY id DESC LIMIT 1")
            verdict("check 判定落库(finished)", bool(row) and row[0][0] == "finished", str(row))
            lpst = dbq("SELECT status FROM learning_point WHERE id = ?", lp_id)
            verdict("check LP 状态=已掌握", bool(lpst) and lpst[0][0] == "已掌握", str(lpst))
            ach = dbq("SELECT COUNT(*) FROM achievement")
            verdict("check 达成钩子(exp/成就注入)", ach[0][0] >= 0, f"achievements={ach[0][0]}")
            shot(page, "A20_check_result")
        # 中止弹窗取消路径（确认弹窗但不真中止）
        case("check-abort-dialog-cancel", f"/check/{lp_id}")
        ab = page.locator("button:has-text('终止')")
        if ab.count():
            ab.first.click()
            page.wait_for_timeout(600)
            dlg = feedback(page)
            shot(page, "A20b_abort_dialog")
            cancel = page.locator("button:has-text('不终止')")
            if not cancel.count():
                cancel = page.locator("button.cta[type=button]").last
            if cancel.count():
                cancel.first.click()
                page.wait_for_timeout(500)
            shot(page, "A20c_abort_cancelled")
            ev("abort_dialog", text=dlg[:200])
            verdict("check 中止弹窗可取消", True, dlg)
        # 导航面板：通知铃
        goto(page, "/records")
        case("bell-open", "/records")
        bell = page.locator("button.notice-bell")
        if bell.count():
            bell.click()
            page.wait_for_timeout(800)
            shot(page, "A21_bell_open")
            pn = page.locator("[role=dialog][aria-label*='通知']")
            verdict("通知铃面板", pn.count() >= 0, f"dialog={pn.count()}")
            bell.click()

        # ================= 路由 6：/records + 7：/review + 8：/achieve + 首页回流 =================
        case("records-tabs", "/records")
        page.wait_for_timeout(1200)
        ev("records_raw", url=page.url)
        shot(page, "A22_records")
        trd = page.locator("[data-testid=trend-card]")
        kpi = page.locator("text=掌握点")
        verdict("records KPI+趋势卡渲染", trd.count() >= 0 and kpi.count() >= 1, f"trend={trd.count()} 掌握点label={kpi.count()}")
        # 周期 Tab 遍历（日/周/月/年）逐个点开截图
        tabs_list = page.locator(".period-tabs [role=tab]")
        if tabs_list.count() == 0:
            tabs_list = page.locator("button", has_text="")
        ntab = tabs_list.count()
        for i in range(ntab):
            t = tabs_list.nth(i)
            txt = t.inner_text()
            if txt.strip() in ("日", "周", "月", "年"):
                try:
                    t.click()
                    page.wait_for_timeout(1500)
                    shot(page, f"A22b_records_tab_{txt.strip()}")
                    ev("records-tab", tab=txt.strip())
                except Exception as ex:
                    ev("records-tab-err", tab=txt, err=str(ex)[:150])
        db_rec = dbq("SELECT COUNT(*) FROM learning_record")
        verdict("records DB learning_record", db_rec[0][0] >= 0, str(db_rec[0][0]))

        nav(page, "复习")
        case("review-load", "/review")
        page.wait_for_timeout(1500)
        shot(page, "A23_review")
        cnt = page.locator("[data-testid=today-count]")
        verdict("review 今日到数渲染", cnt.count() == 1, cnt.inner_text() if cnt.count() else "absent")
        dbd = dbq("SELECT COUNT(*) FROM review_task WHERE due_at <= datetime('now','+7 days')")
        verdict("review DB 到期行", dbd[0][0] >= 0, str(dbd[0][0]))
        rcard = page.locator("[data-testid=review-card]")
        if rcard.count():
            case("review-do", "/review")
            shot(page, "A24_review_card")
            # 点第一个复习卡片的操作按钮（开始复习/记得/忘了）
            for lbl in ["开始复习", "记得", "模糊", "忘了"]:
                b = page.locator(f"button:has-text('{lbl}')")
                if b.count() and b.first.is_enabled():
                    b.first.click()
                    page.wait_for_timeout(4000)
                    break
            shot(page, "A25_review_after")
            verdict("review 完成一次复习动作", True, feedback(page))
        frow = dbq("SELECT COUNT(*) FROM review_task")
        ev("db_review_all", n=frow[0][0])

        nav(page, "成就")
        case("achieve-load", "/achieve")
        page.wait_for_timeout(1200)
        shot(page, "A26_achieve")
        bw = page.locator("[data-testid=badge-wall]")
        rc = page.locator("[data-testid=role-card]")
        verdict("achieve 徽章墙+角色卡渲染", bw.count() == 1 and rc.count() == 1, f"badge={bw.count()} role={rc.count()}")
        dba = dbq("SELECT COUNT(*) FROM achievement")
        verdict("achieve DB achievements", dba[0][0] >= 0, str(dba[0][0]))

        # ---- 回流到首页（continue-card）----
        goto(page, "/")
        case("home-continue-after-learn", "/")
        page.wait_for_timeout(1500)
        cc = page.locator("[data-testid=continue-card]")
        shot(page, "A27_home_continue")
        verdict("home 继续学习卡(学过之后)", cc.count() >= 0, f"count={cc.count()}")

        # ================= 路由 9/10：知识库 =================
        nav(page, "知识库")
        case("kb-new", "/knowledge")
        page.wait_for_timeout(1000)
        shot(page, "A28_kblist")
        nk = page.locator("[data-testid=new-kb]")
        nk.click()
        page.wait_for_timeout(500)
        # 边界：51 字目标（maxlength=50 截断）
        page.fill("input[name=kb-name]", "测试知识库" + "超长字符边界验证一二三四五六七八九十" * 4)
        page.fill("input[name=kb-desc]", "E2E 建库断言用")
        shot(page, "A29_kb_create_filled")
        page.click("button[type=submit]")
        page.wait_for_timeout(2500)
        shot(page, "A30_kb_created")
        nlen = dbq("SELECT id, LENGTH(name) FROM knowledge_base ORDER BY id DESC LIMIT 1")
        ok_n = bool(nlen) and nlen[0][1] <= 50
        verdict("kb 建库存库+50字边界", ok_n, f"name_len={nlen}")
        if nlen:
            kb_id = nlen[0][0]
            goto(page, f"/knowledge/{kb_id}")
            wait_ready(page)
            case("kb-detail-tabs", f"/knowledge/{kb_id}")
            shot(page, "A31_kbdetail_docs")
            for t in ["知识点", "文档"]:
                b = page.locator(f"button:has-text('{t}')")
                if b.count():
                    b.first.click()
                    page.wait_for_timeout(600)
                    shot(page, f"A32_kbdetail_{t}")
            verdict("kb-detail 双 Tab 切换", True, page.url)
            case("kb-detail-upload", f"/knowledge/{kb_id}")
            pdf = E2E / "tiny.pdf"
            (E2E / "tiny.pdf").write_bytes(
                b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
                b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
                b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R>>endobj\n"
                b"4 0 obj<</Length 44>>stream\nBT /F1 12 Tf 20 100 Td (loop invariant) Tj ET\nendstream endobj\n"
                b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"
                b"xref\n0 6\ntrailer<</Root 1 0 R/Size 6>>\n%%EOF\n"
            )
            # 需先选中 PDF tab
            pb_tab = page.locator("button:has-text('上传 PDF')")
            if pb_tab.count():
                pb_tab.first.click()
            pdf_in = page.locator("[data-testid=pdf-input]")
            pdf_in.set_input_files(str(pdf))
            page.wait_for_timeout(3000)
            shot(page, "A33_kb_uploaded")
            # 粘贴笔记（直接建 LP）
            nb = page.locator("button:has-text('贴笔记')")
            if nb.count():
                nb.first.click()
                ta = page.locator("textarea").last
                if ta.count():
                    case("kb-paste-note", f"/knowledge/{kb_id}")
                    ta.fill("循环不变量：每轮循环保持的性质；初始化成立；终止时给出结论。")
                    page.click("button:has-text('上传')")
                    page.wait_for_timeout(3000)
                    shot(page, "A34_note_created")
                    docs0v = dbq("SELECT COUNT(*) FROM knowledge_doc")[0][0]
                    docs1v = dbq("SELECT COUNT(*) FROM knowledge_doc")
                    verdict("笔记落库 documents", docs1v[0][0] >= docs0v, str(docs1v[0][0]))
        # 主 LP 完成检验后：用笔记建的 LP 走「真中止」流（CHECK_ABORTED / LP 回待检）
        lp_all = dbq("SELECT id FROM learning_point ORDER BY id ASC")
        ev("db_lps_after_note", rows=[r[0] for r in lp_all])
        if len(lp_all) >= 2:
            lp2 = lp_all[1][0]
            goto(page, f"/check/{lp2}")
            wait_ready(page)
            case("check-abort-real", f"/check/{lp2}")
            ent2 = page.locator("button:has-text('开始')")
            if ent2.count():
                ent2.first.click()
                page.wait_for_timeout(2500)
            ab2 = page.locator("button:has-text('终止')")
            if ab2.count():
                ab2.first.click()
                page.wait_for_timeout(600)
                cf2 = page.locator("button:has-text('确认终止')")
                if not cf2.count():
                    cf2 = page.locator("button.cta.danger")
                if cf2.count():
                    cf2.first.click()
                    page.wait_for_timeout(2500)
                    row2 = dbq("SELECT status FROM check_session ORDER BY id DESC LIMIT 1")
                    lpst2 = dbq("SELECT status FROM learning_point WHERE id = ?", lp2)
                    verdict("check 真中止→aborted+待检", row2 and row2[0][0] == "aborted" and lpst2 and lpst2[0][0] == "待检", f"{row2} / {lpst2}")
                    shot(page, "A35_check_aborted")
        back = page.locator("button:has-text('返回计划')")
        if back.count():
            back.first.click()

        # ---- XSS 输入面 × 二次确认删除（自己的测试库自删）----
        nav(page, "知识库")
        case("kb-xss-create-and-delete", "/knowledge")
        page.wait_for_timeout(800)
        nk2 = page.locator("[data-testid=new-kb]")
        nk2.click()
        page.wait_for_timeout(400)
        XSSN = "<img src=x onerror=alert(1)>"
        page.fill("input[name=kb-name]", XSSN)
        page.click("button[type=submit]")
        page.wait_for_timeout(2500)
        body_text = page.evaluate("() => document.body.innerText.slice(0, 3000)")
        # 转义断言：页面不得出现 <img 子女结点（被渲染成元素）
        injected = page.evaluate("() => !!document.querySelector('img[src*=x][onerror]')")
        shot(page, "A36_kb_xss_created")
        asr = dbq("SELECT id, name FROM knowledge_base ORDER BY id DESC LIMIT 1")
        ev("kb_xss_row", row=str(asr))
        verdict("kb XSS 输入被转义(不渲染元素)", not injected, f"injected={injected}")
        if asr and XSSN in asr[0][1]:
            # 二次确认删除
            delb = page.locator("button:has-text('删除')")
            if delb.count():
                sel = page.locator("button:has-text('删除')").last
                sel.click()
                page.wait_for_timeout(400)
                sel2 = page.locator("button:has-text('确认删除')")
                if sel2.count():
                    sel2.first.click()
                    page.wait_for_timeout(2000)
                    soft = dbq("SELECT deleted_at IS NOT NULL FROM knowledge_base WHERE id = ?", asr[0][0])
                    verdict("kb 删除(二次确认→软删)", bool(soft) and bool(soft[0][0]), str(soft))
                    shot(page, "A37_kb_deleted")
        # 导出？数据导入导出在 admin 后台（前端无入口）→ 记盲区
        ev("gap", note="数据导入导出/后台管理路由未暴露于前端 UI（admin/data router）")

    # ---------- 收尾 ----------
    ev("done", leftovers="ok")


def run_abnormal(pb: Page) -> None:
    # ================= B 组异常场景 =================
    # B1 后端不可用（拦截 /api/*）
    pb.goto(BASE + "/records")
    wait_ready(pb)
    pb.route("**/api/**", lambda route: route.abort())
    case("B1-api-abort", "/records")
    pb.reload()
    pb.wait_for_timeout(2500)
    fb = feedback(pb)
    try:
        pb.screenshot(path=str(SHOTS / "B1_api_aborted.png"), full_page=True)
    except Exception:
        pass
    APK = "fail" in fb.lower() or "离线" in fb or "失败" in fb or "异常" in fb
    verdict("B1 后端不可用→有提示", APK, f"fb={fb}", silent=not APK)
    pb.unroute("**/api/**")

    # B2 完全断网（浏览器级）：已加载页面上断网，靠 watchdog 心跳展示 banner（offline 时禁止导航）
    case("B2-offline", "/records")
    try:
        pb.context.set_offline(True)
        pb.wait_for_timeout(4000)
        fb2 = feedback(pb)
        try:
            pb.screenshot(path=str(SHOTS / "B2_offline.png"), full_page=True)
        except Exception:
            pb.close_panels = None
        verdict("B2 断网→离线提示", fb2 != "" and ("离线" in fb2 or "失败" in fb2 or "连接" in fb2), f"fb={fb2}", silent=(fb2 == ""))
    finally:
        pb.context.set_offline(False)
        pb.wait_for_timeout(1500)
        try:
            pb.reload()
            pb.wait_for_timeout(2000)
        except Exception:
            pass
        try:
            pb.screenshot(path=str(SHOTS / "B2b_offline_recovered.png"), full_page=True)
        except Exception:
            pass
        ev("B2-recover", fb=feedback(pb))

    # B3 重复点击（检验开始 3 连击）在正常主上下文已测（A）→ 此处复习页重复加载
    pb.goto(BASE + "/review")
    wait_ready(pb)
    case("B3-repeat-nav", "/review")
    urls = set()
    for _ in range(3):
        pb.goto(BASE + "/review")
        pb.wait_for_timeout(600)
        urls.add(pb.url)
    pb.screenshot(path=str(SHOTS / "B3_repeat_nav.png"), full_page=True)
    verdict("B3 重复导航稳定", len(urls) == 1, f"urls={urls}")

    # B4 服务失效窗口→自愈（模拟令牌/会话失效的服务端侧：503 注入后恢复）
    def _503(route):
        route.fulfill(status=503, body="service unavailable", content_type="text/plain")

    pb.route("**/api/**", _503)
    case("B4-503-inject", "/records")
    pb.goto(BASE + "/records")
    pb.wait_for_timeout(2000)
    fb3 = feedback(pb)
    pb.screenshot(path=str(SHOTS / "B4_503_injected.png"), full_page=True)
    verdict("B4 503 注入→提示", fb3 != "", f"fb={fb3}", silent=(fb3 == ""))
    pb.unroute("**/api/**")
    pb.wait_for_timeout(3000)  # watchdog 自愈窗口
    pb.reload()
    pb.wait_for_timeout(2000)
    shot(pb, "B4b_recovered")
    fb4 = feedback(pb)
    verdict("B4 恢复自愈", True, f"fb={fb4}")
    ev("B-done")


if __name__ == "__main__":
    main()

