"""红线扫描（T-014 规则 2；constitution 一.5/一.6、二.5）。

禁令（任务口径三条 + 落点范围）：
1. 监听非回环地址——出现 `0.0.0.0`；
2. 前端/后端源码硬编码密钥——`api_key/secret/token` 直接赋字符串值（密钥只准进 .env）；
3. `console.log` 打印 token——日志/控制台泄密。

定域规则段（T-030 规则 2；02-ding-domain.md，constitution 对定域门禁）：
4. ding-llm-no-schema——定域 AI 决策点①②③（diagnostics/decompose）`call_llm` 调用
   必须带 `schema=`（AST 级检查，缺即命中；constitution 二.3 结构化校验强制）；
5. ding-admin-in-business——定域业务代码出现 `admin_*` 调用（data 层：admin 入口仅限测试）；
6. ding-api-userid-face——定域 router/schema 的 API 面出现 `user_id` 输入参数
   （identity 只想来自签名 cookie，租户恒 LOCAL，security §2）；
7. ding-db-secret——定域 SQL 写路径携密钥载荷列（密钥不落库，security §2/constitution 二.8）；
8. ding-error-naming——错误码枚举出现 `ERROR_001` 式命名（枚举=表序号名，constitution 一.12）。

业务源码范围扫描；测试与桩文件豁免（其假 key 正是为被测代码服务）。
退出码：0=0 命中；1=有命中（打印 file:line:片段）。
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

SCAN_DIRS = [
    REPO_ROOT / "backend" / "app",
    REPO_ROOT / "frontend" / "src",
    REPO_ROOT / "frontend" / "public",
]
FILE_GLOBS = ("*.py", "*.ts", "*.js", "*.vue", "*.bat")

RULES = [
    ("wildcard-bind", re.compile(r"0\.0\.0\.0")),
    (
        "hardcoded-secret",
        re.compile(r"(api_key|apikey|secret|token)\s*[:=]\s*[\"'][A-Za-z0-9+/_\-]{16,}[\"']", re.IGNORECASE),
    ),
    ("console-log-token", re.compile(r"console\.log\s*\(.*token", re.IGNORECASE)),
]

# --------------------------------------------------------------------------- #
# 定域规则段（T-030）：诊断+拆解+计划四个模块 + decompose 任务体
# --------------------------------------------------------------------------- #
DING_MODULES = (
    REPO_ROOT / "backend" / "app" / "modules" / "diagnostics",
    REPO_ROOT / "backend" / "app" / "modules" / "goals",
    REPO_ROOT / "backend" / "app" / "modules" / "plans",
    REPO_ROOT / "backend" / "app" / "modules" / "points",
    REPO_ROOT / "backend" / "app" / "jobs" / "tasks",
)

DING_ADMIN_RE = re.compile(r"admin_(q|q_one|execute|scalar)\(")
DING_API_RE = re.compile(r"\bdef\s+\w+\([^)]*\buser_id\s*:")
DING_DB_SECRET_RE = re.compile(
    r"(INSERT\s+INTO\s+\w+|UPDATE\s+\w+)[^\"']*\b(api_key|secret|token)\b", re.IGNORECASE
)
DING_ERROR_NAMING_RE = re.compile(r"^(ERROR_\d+|CODE_\d+|E_\d+)[ \t]*[:=]")
DING_API_FILE_SUFFIX = re.compile(r"(router|schema)\.py$")

# 注释/文档自述行豁免前缀（ding 段沿用基础段口径）
_SKIP_PREFIX = ("#", "//", "*", "<!--")


def is_exempt(path: Path) -> bool:
    parts = {p.lower() for p in path.parts}
    if "node_modules" in parts or "dist" in parts or "__pycache__" in parts:
        return True
    name = path.name.lower()
    return ".test." in name or name.startswith("test_")


def scan() -> list[str]:
    hits: list[str] = []
    for root in SCAN_DIRS:
        for glob in FILE_GLOBS:
            for file in root.rglob(glob):
                if is_exempt(file):
                    continue
                try:
                    text = file.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for i, line in enumerate(text.splitlines(), start=1):
                    stripped = line.strip()
                    if stripped.startswith("#") or stripped.startswith("//"):
                        continue  # 注释/文档自述禁令不算实现
                    for rule, pattern in RULES:
                        if pattern.search(line):
                            rel = file.relative_to(REPO_ROOT).as_posix()
                            hits.append(f"{rule}: {rel}:{i}: {stripped[:100]}")
    # 根目录启动脚本也在口径内（0.0.0.0 绑定红线）
    for bat in REPO_ROOT.glob("*.bat"):
        text = bat.read_text(encoding="utf-8", errors="ignore")
        for i, line in enumerate(text.splitlines(), start=1):
            if "0.0.0.0" in line and not line.strip().startswith(("rem", "#")):
                hits.append(f"wildcard-bind: {bat.name}:{i}: {line.strip()[:100]}")
    return hits


def _ding_files() -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = []
    for root in DING_MODULES:
        if not root.exists():
            continue
        for py in sorted(root.rglob("*.py")):
            if is_exempt(py):
                continue
            files.append((py, py.read_text(encoding="utf-8", errors="ignore")))
    return files


def _py_callllm_missing_schema(text: str) -> int:
    """AST 检查：call_llm(...) 缺 `schema=` 关键字参数（决策点①②③ 强制）。"""
    bad = 0
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return 0  # 语法错误由其自身测试/自检出口兜住，不越权扫描
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
            if name == "call_llm" and not any(k.arg == "schema" for k in node.keywords):
                bad += 1
    return bad


def scan_ding() -> list[str]:
    """定域规则段（T-030）：返回命中列表（rule: file:line: 片段）。"""
    hits: list[str] = []

    # ding-error-naming：错误码枚举/前端镜像文件中 ERROR_001 式成员命名
    enum_files = [
        REPO_ROOT / "backend" / "app" / "core" / "error_codes.py",
        REPO_ROOT / "frontend" / "src" / "services" / "errors.ts",
    ]
    for ef in enum_files:
        if not ef.exists():
            hits.append(f"ding-error-naming: {ef.relative_to(REPO_ROOT).as_posix()}: 文件缺失")
            continue
        content = ef.read_text(encoding="utf-8", errors="ignore")
        for i, line in enumerate(content.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith(("#", "//")) or not stripped:
                continue
            if DING_ERROR_NAMING_RE.search(stripped):
                rel = ef.relative_to(REPO_ROOT).as_posix()
                hits.append(f"ding-error-naming: {rel}:{i}: {stripped[:100]}")

    for file, text in _ding_files():
        rel = file.relative_to(REPO_ROOT).as_posix()

        # ding-llm-no-schema：AST 面（决策点①②③ 必须带 schema=）
        if _py_callllm_missing_schema(text):
            hits.append(f"ding-llm-no-schema: {rel}: call_llm 缺 schema= 关键字（决策点强制结构化）")

        # ding-admin-in-business：定域业务代码禁 admin_*（仅测试入口）
        api_file = bool(DING_API_FILE_SUFFIX.search(file.name))
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(_SKIP_PREFIX):
                continue  # 注释/文档自述禁令不算实现
            if DING_ADMIN_RE.search(stripped):
                hits.append(f"ding-admin-in-business: {rel}:{i}: {stripped[:100]}")
            if api_file and DING_API_RE.search(stripped):
                hits.append(f"ding-api-userid-face: {rel}:{i}: {stripped[:100]}")
            if DING_DB_SECRET_RE.search(stripped):
                hits.append(f"ding-db-secret: {rel}:{i}: {stripped[:100]}")
    return hits


def main() -> int:
    hits = scan()
    ding_hits = scan_ding()
    if hits or ding_hits:
        print(f"红线扫描命中 {len(hits) + len(ding_hits)} 处：")
        for h in hits + ding_hits:
            print("  " + h)
        return 1
    print(
        "红线扫描 0 命中（wildcard-bind / hardcoded-secret / console-log-token"
        " + 定域段 ding-llm-no-schema / ding-admin / ding-api-userid / ding-db-secret / ding-error-naming）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
