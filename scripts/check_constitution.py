"""红线扫描（T-014 规则 2；constitution 一.5/一.6、二.5）。

禁令（任务口径三条 + 落点范围）：
1. 监听非回环地址——出现 `0.0.0.0`；
2. 前端/后端源码硬编码密钥——`api_key/secret/token` 直接赋字符串值（密钥只准进 .env）；
3. `console.log` 打印 token——日志/控制台泄密。
业务源码范围扫描；测试与桩文件豁免（其假 key 正是为被测代码服务）。
退出码：0=0 命中；1=有命中（打印 file:line:片段）。
"""
from __future__ import annotations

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


def main() -> int:
    hits = scan()
    if hits:
        print(f"红线扫描命中 {len(hits)} 处：")
        for h in hits:
            print("  " + h)
        return 1
    print("红线扫描 0 命中（wildcard-bind / hardcoded-secret / console-log-token）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
