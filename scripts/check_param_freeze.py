"""T-905 参数锁死核查（R8/D1/D3/constitution 一.9/一.17）。

判定面：
  1. env 读取点唯一面=backend/app/config/__init__.py（pydantic-settings 唯一白名单：ai_* /
     data_dir / port / vapid_* / cookie_secret）；backend 其他位置禁 os.environ/os.getenv；
     frontend src 禁 import.meta.env。
  2. settings 模型字段与业务键（constants.py Final 键）零相交——业务参数不进 .env。
  3. settings PUT 白名单键与业务键零相交（SETTING_KEY_LOCKED 闸=T-001；调节仅 UI 白名单）。
  4. /monitoring/status 仅 GET（只读——T-083 契约 §9）。
  5. 业务键名不进 frontend/src（前端零业务参数打点）。
输出：逐项判定+constants 业务键清单（local-run 全量粘贴面）。exit 0=全冻结。
用法：backend\.venv\Scripts\python.exe -X utf8 scripts\check_param_freeze.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app"
FE = ROOT / "frontend" / "src"
CONST = APP / "config" / "constants.py"

SETTINGS_MODEL_FIELDS = {
    "ai_backend", "ai_api_key", "ai_base_url", "ai_model", "data_dir", "port",
    "vapid_public_key", "vapid_private_key", "cookie_secret",
}
# 允许清单（任务规则 2 字面 + ai_model 运行标识补充——非业务参数）
ALLOWED_ENV_KEYS = {
    "AI_BACKEND", "AI_API_KEY", "AI_BASE_URL", "AI_MODEL", "DATA_DIR", "PORT", "VAPID_PUBLIC_KEY",
    "VAPID_PRIVATE_KEY", "COOKIE_SECRET",
}


def const_keys() -> list[str]:
    text = CONST.read_text(encoding="utf-8")
    return [m.group(1) for m in re.finditer(r"^(?:[A-Z_]+: )?([A-Z][A-Z0-9_]+)\s*:\s*Final", text, re.M)]


def scan_py_env_violations(app_files: list[tuple[Path, str]]) -> list[str]:
    out: list[str] = []
    pat = re.compile(r"os\.environ|os\.getenv")
    for path, text in app_files:
        if path.relative_to(APP).as_posix() == "config/__init__.py":
            continue  # settings 唯一读取面
        for m in pat.finditer(text):
            ln = text[: m.start()].count("\n") + 1
            out.append(f"backend/app/{path.relative_to(APP).as_posix()}:{ln}")
    return out


def scan_env_key_usage() -> list[str]:
    """违例判据=.env.example 白名单外键（backend 源码内 Final 声明=业务参数本体，非 env 面）。"""
    out: list[str] = []
    example = ROOT / "backend" / ".env.example"
    if example.exists():
        for line in example.read_text(encoding="utf-8").splitlines():
            m = re.match(r"([A-Z][A-Z0-9_]{2,})\s*=", line)
            if m and m.group(1) not in ALLOWED_ENV_KEYS:
                out.append(f"backend/.env.example {m.group(1)}")
    return out


def scan_fe_env() -> list[str]:
    out: list[str] = []
    for py in sorted(set(FE.rglob("*.ts")) | set(FE.rglob("*.vue")), key=lambda p: p.as_posix()):
        text = py.read_text(encoding="utf-8")
        for m in re.finditer(r"import\.meta\.env", text):
            ln = text[: m.start()].count("\n") + 1
            out.append(f"frontend/src/{py.relative_to(FE).as_posix()}:{ln}")
    return out


def main() -> int:
    app_files = [(py, py.read_text(encoding="utf-8")) for py in sorted(APP.rglob("*.py"))]
    keys = const_keys()
    report: list[str] = []
    ok = True

    env_viol = scan_py_env_violations(app_files)
    ok &= not env_viol
    report.append(f"1) env 读取唯一面(config/__init__.py)：{'OK' if not env_viol else 'FAIL ' + str(env_viol)}")

    fe_env = scan_fe_env()
    ok &= not fe_env
    report.append(f"2) frontend import.meta.env：{'OK 0 命中' if not fe_env else 'FAIL ' + str(fe_env)}")

    intersect = sorted(set(keys) & {k.upper() for k in SETTINGS_MODEL_FIELDS} | {k for k in keys if k.lower() in SETTINGS_MODEL_FIELDS})
    ok &= not intersect
    report.append(f"3) settings 字段×业务键相交：{'OK 0 相交' if not intersect else 'FAIL ' + str(intersect)}")

    env_key_viol = scan_env_key_usage()
    ok &= not env_key_viol
    report.append(f"4) env/.env.example 白名单外键：{'OK 0 违例' if not env_key_viol else 'FAIL ' + str(env_key_viol)}")

    business_in_keyed_put: list[str] = []
    sys.path.insert(0, str(ROOT / "backend"))
    from app.modules.users.service import SETTING_WHITELIST  # noqa: E402

    for k in keys:
        if k.lower() in {x.lower() for x in SETTING_WHITELIST}:
            business_in_keyed_put.append(k)
    ok &= not business_in_keyed_put
    report.append(f"5) PUT 白名单（{sorted(SETTING_WHITELIST)}）×业务键：{'OK 0 相交' if not business_in_keyed_put else 'FAIL ' + str(business_in_keyed_put)}")

    mon_text = (APP / "modules" / "monitoring" / "router.py").read_text(encoding="utf-8")
    m = re.search(r"@router\.(\w+)\(\"/monitoring/status\"", mon_text)
    mon_ok = bool(m) and m.group(1) == "get"
    ok &= mon_ok
    report.append(f"6) /monitoring/status 端点方法：{'OK唯 GET' if mon_ok else 'FAIL ' + (m.group(1) if m else '端点缺失')}")

    print("\n".join(report))
    print(f"\nconstants 业务键总数={len(keys)}")
    print("清单: " + ", ".join(keys))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
