# -*- coding: utf-8 -*-
"""变异测试（validation.md L2）：对 review 调度纯函数自动生成算子/常量变异体，
用 test_t071_review_schedule.py 全集判定 kill。≥60% 通过。"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

ROOT = r"D:\project\OpenAPP\AIStudy\backend"
TARGET = os.path.join(ROOT, "app", "jobs", "tasks", "review_schedule.py")
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
ENV = dict(os.environ, AI_API_KEY="x", AI_BASE_URL="http://127.0.0.1:9/v1", PYTHONUTF8="1")

SRC = open(TARGET, encoding="utf-8").read()
BACKUP = TARGET + ".mutbak"
shutil.copyfile(TARGET, BACKUP)

# (名, 原文, 替换, 等价突变跳过)
MUTANTS = [
    ("MI-01 kept 下一步 min→max", "labels[min(idx + 1, len(labels) - 1)]", "labels[max(idx + 1, len(labels) - 1)]"),
    ("MI-02 decayed 回退 max→min", "labels[min(idx + 1, len(labels) - 1)] if kept else labels[max(idx - 1, 0)]",
     "labels[min(idx + 1, len(labels) - 1)] if kept else labels[min(idx - 1, 0)]"),
    ("MI-03 步进 +1→-1", "min(idx + 1, len(labels) - 1)", "min(idx + 1 - 2, len(labels) - 1)"),
    ("MI-04 边界 0→1（回退下限抬高）", "labels[max(idx - 1, 0)]", "labels[max(idx - 1, 1)]"),
    ("MI-05 封顶 len-1→len（越界循环）", "min(idx + 1, len(labels) - 1)", "min(idx + 1, len(labels))"),
    ("MI-06 kept 判断取反", "if kept else", "if not kept else"),
    ("MI-07 due 缩放 ×→÷", "timedelta(seconds=seconds * float(ai_adjust))", "timedelta(seconds=seconds / float(ai_adjust))"),
    ("MI-08 首档间隔 5m→30m", '_due_at(interval_seconds("5m"), 1.0)', '_due_at(interval_seconds("30m"), 1.0)'),
    ("MI-09 幂等判定 buffer 取反", "if existing is not None:", "if existing is None:"),
    ("MI-10 status 过滤 pending→done", 'AND status = \'pending\' AND deleted_at IS NULL",', 'AND status = \'done\' AND deleted_at IS NULL",'),
]

results = []
for name, old, new in MUTANTS:
    if old not in SRC:
        results.append((name, "NOT-APPLIED", "-"))
        continue
    mutated = SRC.replace(old, new, 1)
    with open(TARGET, "w", encoding="utf-8", newline="") as f:
        f.write(mutated)
    p = subprocess.run(
        [PY, "-X", "utf8", "-m", "pytest", "tests/test_t071_review_schedule.py", "-q", "--no-header"],
        cwd=ROOT, env=ENV, capture_output=True, text=True, timeout=300,
    )
    out = p.stdout or ""
    killed = " passed" in out and not out.startswith(".")
    passed_line = [l for l in out.splitlines() if " passed" in l]
    status = "KILLED" if ("failed" in out or (" passed" in out and not passed_line[0].strip().startswith(f"{sum(1 for _ in range(1))}") )) else "SURVIVED"
    # 更稳：看 pytest 返回码
    status = "KILLED" if p.returncode != 0 else "SURVIVED"
    results.append((name, status, (passed_line[0].strip() if passed_line else out.strip().splitlines()[-1] if out else "no-output")))

with open(TARGET, "w", encoding="utf-8", newline="") as f:
    f.write(SRC)
os.remove(BACKUP)

killed = sum(1 for _, s, _ in results if s == "KILLED")
applied = sum(1 for _, s, _ in results if s != "NOT-APPLIED")
print("== E2E 变异报告（review 调度模块 T-071）==")
for name, status, detail in results:
    print(f"{name:30s} {status:10s} {detail}")
print(f"应用变异体 {applied}，击杀 {killed}，杀灭率 {killed / applied * 100:.0f}%（门槛 60%）")
sys.exit(0 if applied and killed / applied >= 0.6 else 1)
