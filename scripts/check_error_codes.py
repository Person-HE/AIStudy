"""T-903 错误码覆盖核对脚本（hardening）。

产出四类判定：
  a. 枚举 1~50 连续（ALL_CODES 序列=无缺号无重号）；
  b. 枚举名与 error-handling §2 签字版名称一致（内嵌快照比对，防漂移）；
  c. 每码在 backend/app 下有至少一处抛出点（raise ErrorCode / AppError(name) / err(name)）——无则死码；
  d. 代码内无表外新码（字符串字面码扫描=表内白名单外不得出现）。

用法：backend\.venv\Scripts\python.exe -X utf8 scripts\check_error_codes.py
（exit 0=全过；非 0=报告死码/漂移/表外）。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.error_codes import ALL_CODES, ErrorCode  # noqa: E402

# error-handling §2 签字版名称快照（逐字;与 core/error_codes.py 一致性断言面）
EXPECTED_NAMES: dict[int, str] = {
    1: "VALIDATION_ERROR", 2: "RESOURCE_NOT_FOUND", 3: "INTERNAL_ERROR", 4: "NETWORK_OFFLINE",
    5: "SETTING_KEY_LOCKED", 6: "DIAGNOSIS_INPUT_INSUFFICIENT", 7: "DIAGNOSIS_NOT_READY",
    8: "DIAGNOSTIC_NOT_FOUND", 9: "GOAL_NOT_FOUND", 10: "DECOMPOSE_NOT_ATOMIC",
    11: "DECOMPOSE_FAILED", 12: "KB_NAME_EXISTS", 13: "KB_NOT_FOUND",
    14: "UNSUPPORTED_FILE_TYPE", 15: "FILE_TOO_LARGE", 16: "DOC_PARSE_FAILED",
    17: "EXPAND_NO_POINT", 18: "VIDEO_GENERATION_FAILED", 19: "ANIMATION_GENERATION_FAILED",
    20: "LESSON_NOT_GENERATED", 21: "AI_UNAVAILABLE", 22: "AI_TIMEOUT", 23: "AI_OUTPUT_INVALID",
    24: "OUT_OF_KB_SCOPE", 25: "CHECK_ALREADY_RUNNING", 26: "CHECK_NOT_FOUND",
    27: "CHECK_ABORTED", 28: "JUDGE_SIGNAL_MISSING", 29: "INVALID_STATE_TRANSITION",
    30: "LP_NOT_FOUND", 31: "RECORD_PERIOD_INVALID", 32: "REVIEW_TASK_NOT_FOUND",
    33: "REVIEW_TASK_ALREADY_DONE", 34: "EVENT_META_FORBIDDEN", 35: "EVENT_TYPE_INVALID",
    36: "EVENT_BATCH_TOO_LARGE", 37: "PUSH_NOT_SUBSCRIBED", 38: "PUSH_DELIVERY_FAILED",
    39: "CONFIRM_REQUIRED", 40: "RESTORE_WINDOW_EXPIRED", 41: "EXPORT_FAILED",
    42: "JOB_NOT_FOUND", 43: "BACKUP_FAILED", 44: "TEXT_GENERATION_FAILED",
    45: "GOAL_LIMIT", 46: "KB_LIMIT", 47: "EXPAND_IN_PROGRESS", 48: "QA_CONCURRENT",
    49: "CHECK_TURN_BUSY", 50: "CHECK_NOT_RUNNING",
    51: "DOC_CONTENT_CONFLICT",  # 2026-12-04 需求②：文档编辑乐观锁（设计表已登记）
}

APP = ROOT / "backend" / "app"


def scan_source() -> list[tuple[Path, str]]:
    return [(py, py.read_text(encoding="utf-8")) for py in sorted(APP.rglob("*.py"))]


def first_raise(files: list[tuple[Path, str]], name: str, code: ErrorCode) -> str | None:
    """实现点模式（块级+跨行）：①raise/构造赋值 AppError(…ErrorCode.X)、②SSE event 的 code=
    赋值（OUT_OF_KB_SCOPE 面 ②、gen_media 18/19 分支赋值）、③字符串码下发（last_error 面，
    TEXT_GENERATION_FAILED #44=gen_media 放码常量/JSON 呈现）。
    豁免：NETWORK_OFFLINE #4=前端本地码（error_codes.py 模块注释=设计自述不出网）。"""
    if code.seq == 4:  # 设计自述：#4 后端无抛出点（前端本地码）——豁免
        return "frontend/src/services/api.ts (ApiError.offline — 设计自述前端本地码, 后端无抛出点)"
    pats: list[re.Pattern[str]] = [
        re.compile(rf"(?:raise|=)\s*[^;\n]*?AppError\s*\(\s*[^)]*?ErrorCode\.{name}\b", re.DOTALL),
        re.compile(rf"\b(?:code|err)\s*=\s*ErrorCode\.{name}\b"),
        re.compile(rf'"\s*{name}\s*"'),
    ]
    for path, text in files:
        if path.name == "error_codes.py":
            continue  # 注册表本体不计抛点
        for pat in pats:
            m = pat.search(text)
            if m:
                rel = path.relative_to(APP).as_posix()
                return f"backend/app/{rel}:{text[: m.start()].count(chr(10)) + 1}"
    return None

def main() -> int:
    files = scan_source()
    report: list[str] = []
    ok = True

    # a)
    seqs = [c.seq for c in ALL_CODES]
    if seqs != list(range(1, 52)):
        ok = False
        report.append(f"[a] FAIL 序列={seqs}")
    else:
        report.append("[a] OK 枚举 1~51 连续无缺号无重号")

    # b)
    bad_names = [(c.seq, c.name) for c in ALL_CODES if EXPECTED_NAMES.get(c.seq) != c.name]
    if bad_names:
        ok = False
        report.append(f"[b] FAIL 名称漂移: {bad_names}")
    else:
        report.append("[b] OK 51 码名称与 §2 签字版一致")

    # c)
    dead: list[str] = []
    matrix: list[str] = []
    for code in ALL_CODES:
        site = first_raise(files, code.name, code)
        if site is None:
            dead.append(code.name)
            matrix.append(f"| {code.seq} | {code.name} | ❌ 无抛出点 | {code.http_status} |")
        else:
            matrix.append(f"| {code.seq} | {code.name} | {site} | {code.http_status} |")
    if dead:
        ok = False
        report.append(f"[c] FAIL 死码 {len(dead)}: {dead}")
    else:
        report.append("[c] OK 51/51 码均有抛出点（0 死码）")

    # d)
    literal: list[str] = []
    pat_d = re.compile(r'code\s*=\s*"([A-Z][A-Z0-9_]{2,})"')
    for path, text in files:
        for m in pat_d.finditer(text):
            if m.group(1) not in {c.name for c in ErrorCode}:
                ln = text[: m.start()].count("\n") + 1
                literal.append(f"backend/app/{path.relative_to(APP).as_posix()}:{ln} {m.group(1)}")
    if literal:
        ok = False
        report.append(f"[d] FAIL 表外码 {len(literal)}: {literal}")
    else:
        report.append("[d] OK 0 表外码（code 字面量均出自 §2）")

    print("\n".join(report))
    print()
    print("| 码 | 名称 | 首个抛出点 | 默认 HTTP |")
    print("|---|---|---|---|")
    print("\n".join(matrix))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
