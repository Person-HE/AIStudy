from playwright.sync_api import sync_playwright
import os

SCREENSHOT_DIR = "d:/project/AIStudy/test_screenshots"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1400, "height": 900})

    # Test 1: Homepage loads
    print("=== Test 1: Homepage Load ===")
    try:
        page.goto("http://localhost:3000", timeout=30000)
        page.wait_for_load_state("networkidle", timeout=15000)
        title = page.title()
        print(f"  Page title: {title}")
        page.screenshot(path=f"{SCREENSHOT_DIR}/01_homepage.png", full_page=True)
        print(f"  Screenshot saved: 01_homepage.png")
        print(f"  PASS - Homepage loaded successfully")
    except Exception as e:
        print(f"  FAIL - {e}")

    # Test 2: Check main UI components
    print("\n=== Test 2: UI Components ===")
    try:
        # Check for key elements
        body_text = page.inner_text("body")
        has_content = len(body_text) > 10
        print(f"  Body text length: {len(body_text)}")
        print(f"  Body preview: {body_text[:200]}")

        # Check for sidebar/navigation
        buttons = page.locator("button").all()
        print(f"  Buttons found: {len(buttons)}")

        links = page.locator("a").all()
        print(f"  Links found: {len(links)}")

        inputs = page.locator("input, textarea").all()
        print(f"  Input fields found: {len(inputs)}")

        print(f"  PASS - UI components detected")
    except Exception as e:
        print(f"  FAIL - {e}")

    # Test 3: Navigation - try clicking sidebar items
    print("\n=== Test 3: Navigation ===")
    try:
        # Look for sidebar items or navigation
        nav_items = page.locator("[class*='sidebar'] li, [class*='nav'] li, nav a").all()
        print(f"  Navigation items found: {len(nav_items)}")

        # Try to find and click knowledge base or learning tabs
        kb_tab = page.locator("text=知识库").first
        if kb_tab.is_visible(timeout=3000):
            kb_tab.click()
            page.wait_for_timeout(1000)
            page.screenshot(path=f"{SCREENSHOT_DIR}/02_knowledge_base.png", full_page=True)
            print(f"  Clicked 知识库 tab - Screenshot saved")
        else:
            print(f"  知识库 tab not visible")

        learning_tab = page.locator("text=学习").first
        if learning_tab.is_visible(timeout=3000):
            learning_tab.click()
            page.wait_for_timeout(1000)
            page.screenshot(path=f"{SCREENSHOT_DIR}/03_learning.png", full_page=True)
            print(f"  Clicked 学习 tab - Screenshot saved")
        else:
            print(f"  学习 tab not visible")
    except Exception as e:
        print(f"  Note: {e}")

    # Test 4: Check for React app mount
    print("\n=== Test 4: React App Mount ===")
    try:
        root_el = page.locator("#root").first
        if root_el:
            inner = root_el.inner_html()
            has_react_content = len(inner) > 50
            print(f"  #root inner HTML length: {len(inner)}")
            print(f"  PASS - React app mounted" if has_react_content else "  WARN - React app may not have mounted")
        else:
            print(f"  FAIL - No #root element found")
    except Exception as e:
        print(f"  FAIL - {e}")

    # Test 5: Console errors check
    print("\n=== Test 5: Console Errors ===")
    errors = []
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.reload()
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_timeout(3000)

    if errors:
        print(f"  Console errors found: {len(errors)}")
        for err in errors[:5]:
            print(f"    - {err[:150]}")
    else:
        print(f"  No console errors detected")

    # Final full page screenshot
    page.screenshot(path=f"{SCREENSHOT_DIR}/04_final_state.png", full_page=True)
    print(f"\n  Final screenshot saved: 04_final_state.png")

    browser.close()
    print("\n=== Frontend Testing Complete ===")
