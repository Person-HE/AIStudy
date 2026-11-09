## 临时改动登记（可回滚）

### TEMP-FIX-1：frontend/src/pages/Check.vue:33
- 原样：`const offline = computed(() => !session.online);`
- 改为：`const offline = computed(() => session.offline);`
- 原因：session store（stores/session.ts）未导出 online → `!undefined` 恒真 → 检验页全体按钮恒 disabled，E2E 检验链路 100% 阻断（BUG-005，详见 .dd/bug-log.md 与 e2e-report.md §1/§4/§9）
- 回滚方式：还原该行为 `computed(() => !session.online)`，然后在 frontend/ 执行 `npm run build`
- 重建：调 frontend/ `npm run build`（E2E 跑的是 dist 生产模式）

### E2E 脚本登记（不改动产品，全部只读 + 造数在 temp DATA_DIR）
- e2e_run.py —— 主穿越 29 用例（最终 29/29 PASS）
- e2e_followup.py / e2e_followup2.py / e2e_final.py / e2e_final2.py / e2e_final3.py / e2e_close_all.py / e2e_close9.py / e2e_f2b_f4.py / e2e_f2c.py / e2e_f2d.py / dbg_abort.py / dbg3.py —— 尾步专项与单点取证（含 BUG-006 对照实验）
- make_pdf.py —— 生成合法 PDF（F5 边界证据）
- db_tables.py / db_cols.py / db_peek2.py / db_peek3.py —— sqlite 直查工具（证据四方之一）
