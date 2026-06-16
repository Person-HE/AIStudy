"""
End-to-End Test: Frontend -> Backend -> Data Return -> Frontend Display
Tests the complete data flow from UI interaction through API calls to data display
"""
from playwright.sync_api import sync_playwright
import json
import time
import os

SCREENSHOT_DIR = os.path.join(os.path.dirname(__file__), "e2e_screenshots")
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

results = []

def record(name, passed, detail="", screenshot_path=None):
    results.append({"name": name, "passed": passed, "detail": str(detail)[:500]})
    status = "PASS" if passed else "FAIL"
    print(f"  [{status}] {name}")
    if detail:
        print(f"         {str(detail)[:200]}")
    if screenshot_path:
        print(f"         Screenshot: {screenshot_path}")


def api_post(page, url, headers=None, data=None, timeout=120000):
    """POST with extended timeout for LLM calls"""
    return page.request.post(url, headers=headers or {}, data=data, timeout=timeout)


def api_get(page, url, headers=None, timeout=120000):
    """GET with extended timeout for LLM calls"""
    return page.request.get(url, headers=headers or {}, timeout=timeout)


def api_put(page, url, headers=None, data=None, timeout=120000):
    """PUT with extended timeout for LLM calls"""
    return page.request.put(url, headers=headers or {}, data=data, timeout=timeout)


def screenshot(page, name):
    path = os.path.join(SCREENSHOT_DIR, f"{name}.png")
    page.screenshot(path=path, full_page=True)
    return path


def test_e2e():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        # Increase default timeout for API calls (LLM can be slow)
        page = context.new_page()
        page.set_default_timeout(60000)

        # ============================================================
        # 0. Check backend health
        # ============================================================
        print("\n" + "=" * 70)
        print("  0. Backend Health Check")
        print("=" * 70)

        api_ok = False
        try:
            resp = api_get(page,"http://localhost:8000/health")
            api_ok = resp.ok
            record("0.1 Backend /health", api_ok, f"Status: {resp.status}")
        except Exception as e:
            record("0.1 Backend /health", False, str(e))

        if not api_ok:
            print("  Backend not available, skipping tests")
            browser.close()
            return

        # ============================================================
        # 1. Frontend Initial Load
        # ============================================================
        print("\n" + "=" * 70)
        print("  1. Frontend Initial Load")
        print("=" * 70)

        page.goto("http://localhost:3000", timeout=30000)
        page.wait_for_load_state("networkidle", timeout=30000)
        time.sleep(3)  # Wait for auto-login and data loading

        path = screenshot(page, "01_initial_load")
        title = page.title()
        record("1.1 Frontend loads", True, f"Title: {title}", path)

        # Check if the app rendered (look for MOJI branding)
        body_text = page.inner_text("body")
        has_moji = "MOJI" in body_text or "墨迹" in body_text
        record("1.2 MOJI branding visible", has_moji, f"Body contains MOJI: {has_moji}")

        # ============================================================
        # 2. Auto-Login & User Profile API
        # ============================================================
        print("\n" + "=" * 70)
        print("  2. Auto-Login & User Profile")
        print("=" * 70)

        # Check localStorage for token
        token = page.evaluate("() => localStorage.getItem('access_token')")
        record("2.1 Auto-login token stored", bool(token), f"Token exists: {bool(token)}")

        # Test user profile API directly
        if token:
            profile_resp = api_get(page,
                "http://localhost:8000/api/user/profile",
                headers={"Authorization": f"Bearer {token}"}
            )
            profile_ok = profile_resp.ok
            profile_data = profile_resp.json() if profile_ok else {}
            record("2.2 User profile API", profile_ok,
                   f"Name: {profile_data.get('name', 'N/A')}, Email: {profile_data.get('email', 'N/A')}")

        # ============================================================
        # 3. Knowledge Base - Create KB via API
        # ============================================================
        print("\n" + "=" * 70)
        print("  3. Knowledge Base CRUD")
        print("=" * 70)

        if token:
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

            # 3.1 Create KB
            create_resp = api_post(page,
                "http://localhost:8000/api/kb/",
                headers=headers,
                data=json.dumps({"title": "E2E测试知识库", "description": "端到端测试创建的知识库"})
            )
            kb_data = create_resp.json() if create_resp.ok else {}
            kb_id = kb_data.get("id", "")
            record("3.1 Create KB", create_resp.ok,
                   f"KB ID: {kb_id}, Title: {kb_data.get('title', 'N/A')}")

            # 3.2 List KBs
            list_resp = api_get(page,"http://localhost:8000/api/kb/", headers=headers)
            list_data = list_resp.json() if list_resp.ok else []
            record("3.2 List KBs", list_resp.ok and len(list_data) > 0,
                   f"Count: {len(list_data)}")

            # 3.3 Create Node in KB
            node_data = {}
            if kb_id:
                node_resp = api_post(page,
                    f"http://localhost:8000/api/kb/{kb_id}/nodes",
                    headers=headers,
                    data=json.dumps({
                        "title": "Python基础",
                        "content": "Python是一种解释型、面向对象的高级编程语言。支持多种编程范式，包括过程式、面向对象和函数式编程。",
                        "importance": 5,
                        "difficulty": 2,
                        "status": "new",
                        "tags": ["Python", "编程基础"]
                    })
                )
                node_data = node_resp.json() if node_resp.ok else {}
                node_id = node_data.get("id", "")
                record("3.3 Create Node", node_resp.ok,
                       f"Node ID: {node_id}, Title: {node_data.get('title', 'N/A')}")

                # 3.4 Get Nodes Tree
                tree_resp = api_get(page,
                    f"http://localhost:8000/api/kb/{kb_id}/nodes/tree",
                    headers=headers
                )
                tree_data = tree_resp.json() if tree_resp.ok else []
                record("3.4 Get Nodes Tree", tree_resp.ok,
                       f"Nodes count: {len(tree_data)}")

                # 3.5 Update Node
                if node_id:
                    update_resp = api_put(page,
                        f"http://localhost:8000/api/kb/nodes/{node_id}",
                        headers=headers,
                        data=json.dumps({"status": "learning"})
                    )
                    update_data = update_resp.json() if update_resp.ok else {}
                    record("3.5 Update Node Status", update_resp.ok,
                           f"New status: {update_data.get('status', 'N/A')}")

                # 3.6 Get KB Graph
                graph_resp = api_get(page,
                    f"http://localhost:8000/api/kb/{kb_id}/graph",
                    headers=headers
                )
                graph_data = graph_resp.json() if graph_resp.ok else {}
                record("3.6 Get KB Graph", graph_resp.ok,
                       f"Nodes: {len(graph_data.get('nodes', []))}, Links: {len(graph_data.get('links', []))}")

            # 3.7 Update KB
            if kb_id:
                update_kb_resp = api_put(page,
                    f"http://localhost:8000/api/kb/{kb_id}",
                    headers=headers,
                    data=json.dumps({"title": "E2E测试知识库(已更新)"})
                )
                update_kb_data = update_kb_resp.json() if update_kb_resp.ok else {}
                record("3.7 Update KB", update_kb_resp.ok,
                       f"New title: {update_kb_data.get('title', 'N/A')}")

        # ============================================================
        # 8. Behavior Log API (run early, before LLM-heavy tests)
        # ============================================================
        print("\n" + "=" * 70)
        print("  8. Behavior Log API")
        print("=" * 70)

        if token:
            try:
                log_resp = api_post(page,
                    "http://localhost:8000/api/behavior/log",
                    headers=headers,
                    data=json.dumps({"actionType": "VIEW_NODE", "metadata": {"nodeId": node_id}})
                )
                log_data = log_resp.json() if log_resp.ok else {}
                record("8.1 Log Behavior", log_resp.ok,
                       f"Success: {log_data.get('success', 'N/A')}")
            except Exception as e:
                record("8.1 Log Behavior", False, f"Error: {str(e)[:100]}")

        # ============================================================
        # 4. AI Generate Knowledge Nodes
        # ============================================================
        print("\n" + "=" * 70)
        print("  4. AI Generate Knowledge Nodes")
        print("=" * 70)

        if token and kb_id:
            ai_resp = api_post(page,
                f"http://localhost:8000/api/kb/{kb_id}/ai/generate",
                headers=headers,
                data=json.dumps({"topic": "JavaScript基础"})
            )
            ai_data = ai_resp.json() if ai_resp.ok else []
            record("4.1 AI Generate Nodes", ai_resp.ok,
                   f"Generated {len(ai_data)} nodes" if isinstance(ai_data, list) else str(ai_data)[:200])
            if isinstance(ai_data, list) and len(ai_data) > 0:
                record("4.2 AI Node has content", bool(ai_data[0].get("content")),
                       f"First node: {ai_data[0].get('title', 'N/A')}")
        else:
            record("4.1 AI Generate Nodes", False, "No KB ID available")

        # ============================================================
        # 5. Learning Path API
        # ============================================================
        print("\n" + "=" * 70)
        print("  5. Learning Path API")
        print("=" * 70)

        if token:
            # 5.1 Generate Learning Path
            path_resp = api_post(page,
                "http://localhost:8000/api/learning-path/generate",
                headers=headers,
                data=json.dumps({})
            )
            path_data = path_resp.json() if path_resp.ok else {}
            record("5.1 Generate Learning Path", path_resp.ok,
                   f"Path ID: {path_data.get('pathId', 'N/A')}, Docs: {len(path_data.get('documents', []))}")

            # 5.2 Generate Micro Goals (use first node if available)
            if node_id:
                goals_resp = api_post(page,
                    f"http://localhost:8000/api/learning-path/documents/{node_id}/goals",
                    headers=headers
                )
                goals_data = goals_resp.json() if goals_resp.ok else []
                record("5.2 Generate Micro Goals", goals_resp.ok,
                       f"Goals: {len(goals_data) if isinstance(goals_data, list) else 'N/A'}")

                # 5.3 Get Goal Cards
                if isinstance(goals_data, list) and len(goals_data) > 0:
                    goal_id = goals_data[0].get("id", "")
                    if goal_id:
                        cards_resp = api_get(page,
                            f"http://localhost:8000/api/learning-path/goals/{goal_id}/cards",
                            headers=headers
                        )
                        cards_data = cards_resp.json() if cards_resp.ok else {}
                        cards_list = cards_data.get("cards", [])
                        record("5.3 Get Goal Cards", cards_resp.ok,
                               f"Cards: {len(cards_list)}, Types: {[c.get('type') for c in cards_list]}")

                # 5.4 QA with Goal
                if isinstance(goals_data, list) and len(goals_data) > 0:
                    goal_id = goals_data[0].get("id", "")
                    if goal_id:
                        qa_resp = api_post(page,
                            f"http://localhost:8000/api/learning-path/goals/{goal_id}/qa",
                            headers=headers,
                            data=json.dumps({"message": "Python中list和dict有什么区别？", "history": []})
                        )
                        qa_data = qa_resp.json() if qa_resp.ok else {}
                        record("5.4 QA with Goal", qa_resp.ok,
                               f"Reply: {qa_data.get('reply', 'N/A')[:100]}")

        # ============================================================
        # 6. Assessment API
        # ============================================================
        print("\n" + "=" * 70)
        print("  6. Assessment API")
        print("=" * 70)

        if token:
            # 6.1 Generate Quiz
            quiz_resp = api_post(page,
                "http://localhost:8000/api/assessment/quiz/generate",
                headers=headers,
                data=json.dumps({
                    "documentIds": [node_id] if node_id else [],
                    "difficultyLevel": "medium",
                    "questionCount": 3
                })
            )
            quiz_data = quiz_resp.json() if quiz_resp.ok else {}
            session_id = quiz_data.get("sessionId", "")
            questions = quiz_data.get("questions", [])
            record("6.1 Generate Quiz", quiz_resp.ok,
                   f"Session: {session_id[:16]}..., Questions: {len(questions)}")

            # 6.2 Verify Answer
            if questions:
                q_id = questions[0].get("id", "")
                q_content = questions[0].get("content", "")
                q_type = questions[0].get("type", "")
                q_options = questions[0].get("options", None)
                verify_resp = api_post(page,
                    "http://localhost:8000/api/assessment/quiz/verify",
                    headers=headers,
                    data=json.dumps({
                        "questionId": q_id,
                        "userAnswer": ["A"],
                        "questionContent": q_content,
                        "questionType": q_type,
                        "options": q_options,
                    })
                )
                verify_data = verify_resp.json() if verify_resp.ok else {}
                record("6.2 Verify Answer", verify_resp.ok,
                       f"Correct: {verify_data.get('isCorrect', 'N/A')}")

            # 6.3 Submit Quiz
            if session_id:
                submit_resp = api_post(page,
                    "http://localhost:8000/api/assessment/quiz/submit",
                    headers=headers,
                    data=json.dumps({
                        "sessionId": session_id,
                        "answers": [{"questionId": q.get("id", ""), "answer": ["A"]} for q in questions]
                    })
                )
                submit_data = submit_resp.json() if submit_resp.ok else {}
                record("6.3 Submit Quiz", submit_resp.ok,
                       f"Score: {submit_data.get('score', 'N/A')}")

            # 6.4 Start Feynman Chat
            chat_resp = api_post(page,
                "http://localhost:8000/api/assessment/chat/start",
                headers=headers,
                data=json.dumps({
                    "mode": "feynman",
                    "documentIds": [node_id] if node_id else [],
                    "difficultyLevel": "easy"
                })
            )
            chat_data = chat_resp.json() if chat_resp.ok else {}
            chat_session_id = chat_data.get("sessionId", "")
            record("6.4 Start Feynman Chat", chat_resp.ok,
                   f"Initial: {chat_data.get('initialMessage', 'N/A')[:80]}")

            # 6.5 Send Chat Message
            if chat_session_id:
                msg_resp = api_post(page,
                    "http://localhost:8000/api/assessment/chat/message",
                    headers=headers,
                    data=json.dumps({
                        "sessionId": chat_session_id,
                        "message": "Python变量不需要声明类型，直接赋值就行",
                        "isTimeout": False
                    })
                )
                msg_data = msg_resp.json() if msg_resp.ok else {}
                record("6.5 Send Chat Message", msg_resp.ok,
                       f"Reply: {msg_data.get('reply', 'N/A')[:80]}")

            # 6.6 End Chat
            if chat_session_id:
                end_resp = api_post(page,
                    "http://localhost:8000/api/assessment/chat/end",
                    headers=headers,
                    data=json.dumps({"sessionId": chat_session_id})
                )
                end_data = end_resp.json() if end_resp.ok else {}
                record("6.6 End Chat & Get Report", end_resp.ok,
                       f"Score: {end_data.get('score', 'N/A')}, Strengths: {len(end_data.get('strengths', []))}")

        # ============================================================
        # 7. Companion API
        # ============================================================
        print("\n" + "=" * 70)
        print("  7. Companion API")
        print("=" * 70)

        if token:
            # 7.1 Start Companion
            start_resp = api_post(page,
                "http://localhost:8000/api/companion/start",
                headers=headers,
                data=json.dumps({"kbId": kb_id} if kb_id else {}),
                timeout=180000
            )
            start_data = start_resp.json() if start_resp.ok else {}
            record("7.1 Start Companion", start_resp.ok,
                   f"Status: {start_data.get('status', 'N/A')}")

            # 7.2 Get Companion State
            state_resp = api_get(page,
                "http://localhost:8000/api/companion/state",
                headers=headers
            )
            state_data = state_resp.json() if state_resp.ok else {}
            record("7.2 Get Companion State", state_resp.ok,
                   f"Status: {state_data.get('status', 'N/A')}")

            # 7.3 Daily Plan
            try:
                plan_resp = api_post(page,
                    "http://localhost:8000/api/companion/plan",
                    headers=headers,
                    data=json.dumps({"kbId": kb_id} if kb_id else {"kbId": ""}),
                    timeout=180000
                )
                plan_data = plan_resp.json() if plan_resp.ok else {}
                record("7.3 Daily Plan", plan_resp.ok,
                       f"Message: {plan_data.get('message', 'N/A')[:80]}")
            except Exception as e:
                record("7.3 Daily Plan", False, f"Timeout/Error: {str(e)[:100]}")

            # 7.4 Gap Fill
            try:
                gap_resp = api_post(page,
                    "http://localhost:8000/api/companion/gap-fill",
                    headers=headers,
                    data=json.dumps({"assessmentResults": {"score": 60, "wrong_questions": ["q1"], "weak_areas": ["变量"]}}),
                    timeout=180000
                )
                gap_data = gap_resp.json() if gap_resp.ok else {}
                record("7.4 Gap Fill", gap_resp.ok,
                       f"Gap nodes: {len(gap_data.get('gapNodes', []))}")
            except Exception as e:
                record("7.4 Gap Fill", False, f"Timeout/Error: {str(e)[:100]}")

            # 7.5 Summarize
            try:
                sum_resp = api_post(page,
                    "http://localhost:8000/api/companion/summarize",
                    headers=headers,
                    data=json.dumps({"kbId": kb_id} if kb_id else {"kbId": ""}),
                    timeout=180000
                )
                sum_data = sum_resp.json() if sum_resp.ok else {}
                record("7.5 Summarize", sum_resp.ok,
                       f"Summary: {sum_data.get('summary', 'N/A')[:80]}")
            except Exception as e:
                record("7.5 Summarize", False, f"Timeout/Error: {str(e)[:100]}")

            # 7.6 Review Note
            try:
                review_resp = api_post(page,
                    "http://localhost:8000/api/companion/review-note",
                    headers=headers,
                    data=json.dumps({
                        "nodeId": node_id if node_id else "",
                        "noteContent": "Python变量不需要声明类型，赋值即创建。数据类型有int, float, str, bool等。"
                    }),
                    timeout=180000
                )
                review_data = review_resp.json() if review_resp.ok else {}
                record("7.6 Review Note", review_resp.ok,
                       f"Adequate: {review_data.get('isAdequate', 'N/A')}")
            except Exception as e:
                record("7.6 Review Note", False, f"Timeout/Error: {str(e)[:100]}")

        # ============================================================
        # 9. Frontend Display Verification
        # ============================================================
        print("\n" + "=" * 70)
        print("  9. Frontend Display Verification")
        print("=" * 70)

        # Reload page to pick up new data
        page.reload(timeout=30000)
        page.wait_for_load_state("networkidle", timeout=30000)
        time.sleep(5)  # Wait for data loading

        path = screenshot(page, "09_after_data_load")
        record("9.1 Page reloads with data", True, f"Screenshot saved", path)

        # Check if knowledge base data is visible
        body_text = page.inner_text("body")
        has_kb = "知识库" in body_text or "KB" in body_text or "E2E" in body_text
        record("9.2 KB section visible", has_kb, f"KB text found: {has_kb}")

        # Navigate to Learning module
        learn_btn = page.locator('button[title="学习路径"]')
        if learn_btn.count() > 0:
            learn_btn.click()
            time.sleep(2)
            path = screenshot(page, "09b_learning_view")
            record("9.3 Learning view loads", True, f"Screenshot saved", path)
        else:
            record("9.3 Learning view loads", False, "Button not found")

        # Navigate to Assessment module
        exam_btn = page.locator('button[title="知识考察"]')
        if exam_btn.count() > 0:
            exam_btn.click()
            time.sleep(2)
            path = screenshot(page, "09c_assessment_view")
            record("9.4 Assessment view loads", True, f"Screenshot saved", path)
        else:
            record("9.4 Assessment view loads", False, "Button not found")

        # Navigate back to KB
        kb_btn = page.locator('button[title="知识库"]')
        if kb_btn.count() > 0:
            kb_btn.click()
            time.sleep(2)
            path = screenshot(page, "09d_kb_view")
            record("9.5 KB view restored", True, f"Screenshot saved", path)

        # ============================================================
        # 10. Cleanup - Delete test KB
        # ============================================================
        print("\n" + "=" * 70)
        print("  10. Cleanup")
        print("=" * 70)

        if token and kb_id:
            del_resp = page.request.delete(
                f"http://localhost:8000/api/kb/{kb_id}",
                headers=headers,
                timeout=30000
            )
            record("10.1 Delete test KB", del_resp.ok or del_resp.status == 204,
                   f"Status: {del_resp.status}")

        browser.close()

    # ============================================================
    # Summary
    # ============================================================
    print("\n" + "=" * 70)
    print("  E2E Test Summary")
    print("=" * 70)

    passed = sum(1 for r in results if r["passed"])
    failed = sum(1 for r in results if not r["passed"])

    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"  [{status}] {r['name']}")
        if not r["passed"]:
            print(f"         Error: {r['detail'][:200]}")

    print(f"\n  Total: {len(results)} | Passed: {passed} | Failed: {failed}")
    print(f"  Pass Rate: {passed}/{len(results)} ({passed/len(results)*100:.1f}%)")

    # Save results
    output_file = os.path.join(os.path.dirname(__file__), "e2e_test_results.json")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump({
            "summary": {"total": len(results), "passed": passed, "failed": failed},
            "results": results
        }, f, ensure_ascii=False, indent=2)
    print(f"\n  Results saved to: {output_file}")
    print(f"  Screenshots saved to: {SCREENSHOT_DIR}")


if __name__ == "__main__":
    test_e2e()
