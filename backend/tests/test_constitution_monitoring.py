"""T-088 监测域红线自检（08-monitoring-domain.md T-088：脚本+测试段扩展，
constitution 一.4/一.7/一.9、二.5/二.7；口径同 rec/review 段）。

映射表（规则→探测器落点）：
- rule 1a keydown 内容/clipboard 采集面 →mon-keydown-content-face / mon-clipboard-face
  （全 frontend/src 行扫，注释自述豁免；只准时间戳口径）；
- rule 1b meta 禁键 → mon-meta-whitelist-single（events 必须引用 shared/meta_whitelist.json
  单源+本地清单重定义 0 出现；禁键字面量键双端扫描，LLM role 消息体豁免）；
- rule 1c status 只读 → mon-status-readonly-const（thresholds{C.IDLE_MS,...} 逐值透传在位 +
  monitoring/events 域源零 settings/env 面）；
- rule 1d 分级唯一 → mon-grade-single-source（backend 其他模块出现 IDLE_MS/STRONG_MS/
  SWITCH_TAB_IMMEDIATE 即越权判定；config/ 与 modules/monitoring/ 豁免）；
  前端 → mon-front-no-threshold-literal（域文件无 180000/300000/600000 等字面量阈值）；
- 文案/激励 → mon-no-gamify-copy（监控模块+前端监控组件零赌博语汇）；
  mon-receipt-no-exp（intervention 回执零 apply_exp/成就写法、前端零 records/points 调用）；
- rule 2 常量冻结 → mon-threshold-const-table（8 常量在位且零 env 面）。
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _load_script():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "check_constitution", root / "scripts" / "check_constitution.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sc = _load_script()


def test_zero_hits_on_real_repo():
    """验收：监测域 9 探测器对真实仓库 0 命中（watchdog 无阈值分支/无字面量阈值等）。"""
    assert sc.scan_monitoring() == []


# --------------------------------------------------------------------------- #
# 1a：keydown 内容面 / clipboard 面
# --------------------------------------------------------------------------- #


def test_detector_keydown_content_and_clipboard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bad = tmp_path / "src"
    bad.mkdir()
    (bad / "x.ts").write_text(
        'window.addEventListener("keydown", (e) => collect(e.key));\n'
        'es.addEventListener("keydown", (e) => save(e.detail));\n'
        "const head = await navigator.clipboard.readText();\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "MON_KEYDOWN_SCOPE_FILES", bad)
    hits = sc.scan_monitoring()
    assert any(
        h.startswith("mon-keydown-content-face") and "e.key" in h and "x.ts" in h for h in hits
    ), hits
    assert any(
        h.startswith("mon-keydown-content-face") and "e.detail" in h and "x.ts" in h for h in hits
    ), hits
    assert any(h.startswith("mon-clipboard-face") and "clipboard.readText" in h for h in hits), hits

    ok = tmp_path / "oksrc"
    ok.mkdir()
    (ok / "clean.ts").write_text(
        '// 红线：keydown 仅时间戳（不读 e.key/e.detail）\n'
        'window.addEventListener("keydown", () => { lastActivityAt = now(); });\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "MON_KEYDOWN_SCOPE_FILES", ok)
    hits = sc.scan_monitoring()
    assert not any(
        h.startswith(("mon-keydown-content-face", "mon-clipboard-face")) for h in hits
    ), hits


# --------------------------------------------------------------------------- #
# 1b：meta 禁键单源 + 字面量键 0 出现（role 消息体豁免）
# --------------------------------------------------------------------------- #


def test_detector_meta_whitelist_single(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # 缺 events 目录 → 目录缺失灯
    monkeypatch.setattr(sc, "MON_BACKEND_DIRS", (tmp_path / "no-moni", tmp_path / "no-events"))
    hits = sc.scan_monitoring()
    assert any(
        h.startswith("mon-meta-whitelist-single") and "模块目录缺失" in h for h in hits
    ), hits

    # events/service.py 未引用 shared 白名单 → 未引用灯
    ev = tmp_path / "no-events2"
    ev.mkdir()
    (ev / "service.py").write_text("def h():\n    return meta\n", encoding="utf-8")
    monkeypatch.setattr(sc, "MON_BACKEND_DIRS", (tmp_path / "no-moni", ev))
    hits = sc.scan_monitoring()
    assert any("未引用 shared/meta_whitelist.json" in h for h in hits), hits

    # 引用白名单 + 本地禁键重定义 → 单源破坏灯；role 消息体 content 豁免；裸 content 键亮灯
    ev3 = tmp_path / "ev3"
    ev3.mkdir()
    (ev3 / "service.py").write_text(
        "from shared.meta_whitelist import ALLOWED  # 单源引用\n"
        "def msgs():\n"
        "    return [{'role': 'user', 'content': body}]\n"
        "def badmeta():\n"
        "    return {'x': 1, 'content': leak}\n"
        "FORBIDDEN_KEYS = ['value']\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "MON_BACKEND_DIRS", (tmp_path / "no-moni", ev3))
    hits = sc.scan_monitoring()
    assert any(h.startswith("mon-meta-whitelist-single") and "content" in h and ":5:" in h
               for h in hits), hits
    assert any(h.startswith("mon-meta-whitelist-single") and "FORBIDDEN_KEYS" in h
               for h in hits), hits
    # role 消息体（{"role": ..., "content": ...} 同行）不得亮灯
    hits_clean = [h for h in hits if "msgs" in h]
    assert hits_clean == [], hits_clean

    # 全合规：引用白名单、role 体、无本地清单、无禁键键面
    ev4 = tmp_path / "ev4"
    ev4.mkdir()
    (ev4 / "service.py").write_text(
        "# 禁键白名单唯一来源=shared/meta_whitelist.json\n"
        "whitelist = load_meta_whitelist()\n"
        "def msgs():\n"
        "    return [{'role': 'user', 'content': body}]\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "MON_BACKEND_DIRS", (tmp_path / "no-moni", ev4))
    hits = sc.scan_monitoring()
    assert not any(h.startswith("mon-meta-whitelist-single") for h in hits), hits


# --------------------------------------------------------------------------- #
# 1c/5：status 只读常量（R8 无 settings/env 面）
# --------------------------------------------------------------------------- #


def test_detector_status_readonly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    router = tmp_path / "router.py"
    router.write_text("def status():\n    return {'x': 1}  # 无透传\n", encoding="utf-8")
    mon = tmp_path / "mon"
    mon.mkdir()
    (mon / "svc.py").write_text("K = os.getenv('IDLE_MS', 0)\n", encoding="utf-8")
    monkeypatch.setattr(sc, "MON_STATUS_FILE", router)
    monkeypatch.setattr(
        sc, "MON_BACKEND_DIRS", (mon, tmp_path / "no-events")
    )
    hits = sc.scan_monitoring()
    assert any(
        h.startswith("mon-status-readonly-const") and "未逐值透传" in h for h in hits
    ), hits
    assert any(
        h.startswith("mon-status-readonly-const") and "getenv" in h for h in hits
    ), hits

    router.write_text(
        "return {'thresholds': {'idle_ms': C.IDLE_MS, 'strong_ms': C.STRONG_MS},"
        " 'hint_cooldown_ms': C.HINT_COOLDOWN_MS}\n",
        encoding="utf-8",
    )
    (mon / "svc.py").write_text("from app.config import constants as C\n", encoding="utf-8")
    hits = sc.scan_monitoring()
    assert not any(h.startswith("mon-status-readonly-const") for h in hits), hits


# --------------------------------------------------------------------------- #
# 1d：分级逻辑单点（backend 越权取用阈值常量 / 前端字面量阈值）
# --------------------------------------------------------------------------- #


def test_detector_grade_single_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    app = tmp_path / "app"
    (app / "config").mkdir(parents=True)
    (app / "modules" / "monitoring").mkdir(parents=True)
    (app / "modules" / "points").mkdir(parents=True)
    (app / "config" / "constants.py").write_text(
        "IDLE_MS = 180_000\n", encoding="utf-8"  # 定义区豁免
    )
    (app / "modules" / "monitoring" / "svc.py").write_text(
        "if duration_ms < C.STRONG_MS:\n    action = 'popup'\n",  # 唯一实现点豁免
        encoding="utf-8",
    )
    (app / "modules" / "points" / "rogue.py").write_text(
        "if idle >= IDLE_MS:\n    local_hint()\n",  # 越权判定亮灯
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "MON_BACKEND_APP_DIR", app)
    # 域文件/目录改指向 tmp（避免重扫真仓文件引入无关命中）
    (app / "modules" / "events").mkdir()
    (app / "modules" / "events" / "service.py").write_text(
        "# 白名单单源 shared/meta_whitelist.json\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "MON_BACKEND_DIRS", (app / "modules" / "monitoring", app / "modules" / "events"))
    hits = sc.scan_monitoring()
    grade_hits = [h for h in hits if h.startswith("mon-grade-single-source")]
    assert any("rogue.py" in h and "IDLE_MS" in h for h in grade_hits), grade_hits
    assert not any("constants.py" in h or "svc.py" in h for h in grade_hits), grade_hits


def test_detector_front_no_threshold_literal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bad = tmp_path / "watchdog.ts"
    bad.write_text(
        "if (idleMs > 180000) {\n  postFocus('switch_tab', 0)\n}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "MON_FRONT_SERVICE_FILES", (bad,))
    monkeypatch.setattr(sc, "MON_FRONT_COMPONENT_DIR", tmp_path / "no-comp")
    hit = sc.scan_monitoring()
    assert any(
        h.startswith("mon-front-no-threshold-literal") and "180000" in h for h in hit
    ), hit
    clean = tmp_path / "watchdog.ts"
    clean.write_text(
        "// 阈值不写死：thresholds.idle_ms 来自 /monitoring/status 一次缓存\n"
        "watchdog.onIdle(Math.round(config.thresholds.idle_ms / 1000), cb)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "MON_FRONT_SERVICE_FILES", (clean,))
    hits = sc.scan_monitoring()
    assert not any(h.startswith("mon-front-no-threshold-literal") for h in hits), hits


# --------------------------------------------------------------------------- #
# 文案/激励：赌博语汇 0、intervention 回执零 exp
# --------------------------------------------------------------------------- #


def test_detector_gamify_copy_and_exp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    mon = tmp_path / "mon"
    mon.mkdir()
    front = tmp_path / "comp"
    front.mkdir()
    (mon / "svc.py").write_text(
        'REASON = "答对就抽积分"\n',
        encoding="utf-8",
    )
    (front / "Panel.vue").write_text(
        "// x\nimport { api } from '../../services/api'\n"
        "const r = await fetch('/api/v1/records/exp')\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "MON_BACKEND_DIRS", (mon, tmp_path / "no-events"))
    monkeypatch.setattr(sc, "MON_FRONT_SERVICE_FILES", ())
    monkeypatch.setattr(sc, "MON_FRONT_COMPONENT_DIR", front)
    hits = sc.scan_monitoring()
    assert any(
        h.startswith("mon-no-gamify-copy") and "积分" in h for h in hits
    ), hits
    assert any(
        h.startswith("mon-receipt-no-exp") and "/api/v1/records" in h for h in hits
    ), hits

    (mon / "svc.py").write_text("REASON = C.HINT_TEXTS[idx]  # 文案取常量组\n", encoding="utf-8")
    (front / "Panel.vue").write_text(
        "// 作答回执只发 intervention 事件（meta: intervention_id/correct/game_type）\n"
        "track('intervention', { intervention_id: 1 })\n",
        encoding="utf-8",
    )
    hits = sc.scan_monitoring()
    assert not any(
        h.startswith("mon-no-gamify-copy") or h.startswith("mon-receipt-no-exp")
        for h in hits
    ), hits


# --------------------------------------------------------------------------- #
# rule 2：阈值常量冻结表（8 常量在位、零 env 面）
# --------------------------------------------------------------------------- #


def test_detector_threshold_const_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    consts = tmp_path / "constants.py"
    consts.write_text(
        "IDLE_MS = os.getenv('IDLE_MS', 180000)\n",  # env 面亮灯
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "MON_CONSTANTS_FILE", consts)
    hits = sc.scan_monitoring()
    assert any(
        h.startswith("mon-threshold-const-table") and "getenv" in h for h in hits
    ), hits
    assert any(
        h.startswith("mon-threshold-const-table") and "HINT_TEXTS" in h for h in hits
    ), hits

    consts.write_text(
        "# 监测阈值 ops §2 D1（R8 不可 env 覆盖）\n"
        "IDLE_MS = 180_000\n"
        "STRONG_MS = 300_000\n"
        "SWITCH_TAB_IMMEDIATE = True\n"
        "HINT_COOLDOWN_MS = 600_000\n"
        "STRONG_COOLDOWN_MS = 1_800_000\n"
        "STRONG_MAX_PER_DAY = 4\n"
        "HINT_TEXTS = ('a', 'b', 'c')\n"
        "STRONG_DEGRADE_REASON = 'fallback'\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "MON_FRONT_SERVICE_FILES", ())
    monkeypatch.setattr(sc, "MON_FRONT_COMPONENT_DIR", tmp_path / "no-comp")
    monkeypatch.setattr(sc, "MON_BACKEND_DIRS", (tmp_path / "no-moni", tmp_path / "no-events"))
    hits = sc.scan_monitoring()
    assert not any(h.startswith("mon-threshold-const-table") for h in hits), hits
