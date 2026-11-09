# -*- coding: utf-8 -*-
"""ux_snapshot 适配器：playwright 1.61+ 已把 syncPlaywright 更名为 sync_playwright，
技能脚本按旧 API 写。此处只补别名，不改技能文件；随后原样转调 ux_snapshot.main()。
"""
import sys
import playwright.sync_api as sp

if not hasattr(sp, "syncPlaywright"):
    sp.syncPlaywright = sp.sync_playwright

SKILL_SCRIPTS = r"E:\Users\LENOVO\Documents\04-提示词和AI技能\AI技能库\06-工程开发\doc-dd-ux\scripts"
if SKILL_SCRIPTS not in sys.path:
    sys.path.insert(0, SKILL_SCRIPTS)

import ux_snapshot  # noqa: E402

if __name__ == "__main__":
    sys.exit(ux_snapshot.main())
