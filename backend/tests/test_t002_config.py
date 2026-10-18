"""T-002 配置层 —— 验收测试。

覆盖 01-scaffold.md T-002 验收：
- 常量表与 ops §2 / flows §7.1 逐值对账（序列长度/数值完全一致）
- 删 .env 可自动重建且含 COOKIE_SECRET
- 业务类 key 无 env 覆盖入口（Settings 不含业务字段）
- AI_BACKEND 仅接受 CLOUD|LOCAL
"""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

import app.config as config_mod
from app.config import Settings, ensure_env_file
from app.config import constants as C

REPO_ROOT = Path(config_mod.__file__).resolve().parents[3]


# ---------- 规则 3：ops §2 冻结值逐条对账 ----------

def test_forget_baseline_matches_ops_2() -> None:
    assert C.FORGET_BASELINE_SECONDS == (300, 1800, 43200, 86400, 172800, 345600, 604800, 1296000, 2592000)
    assert len(C.FORGET_BASELINE_SECONDS) == 9
    assert C.FORGET_CAP_SECONDS == 30 * 86400


def test_monitoring_params_match_ops_2() -> None:
    assert C.IDLE_MS == 180_000
    assert C.STRONG_MS == 300_000
    assert C.HINT_COOLDOWN_MS == 600_000
    assert C.STRONG_COOLDOWN_MS == 1_800_000
    assert C.STRONG_MAX_PER_DAY == 4


def test_notify_rules_match_ops_2_d3() -> None:
    assert C.NOTIFY_REVIEW_DUE_IMMEDIATE == 1
    assert C.NOTIFY_SUPERVISE_TIMES == ("10:00", "20:00")
    assert C.NOTIFY_SUPERVISE_WHEN_ZERO_MINUTES is True
    assert C.NOTIFY_DAILY_TOTAL_MAX == 4


def test_batch_and_upload_limits_match_ops_2() -> None:
    assert C.EVENT_BATCH_MAX == 200
    assert C.PDF_MAX_BYTES == 20 * 1024 * 1024
    assert C.UPLOAD_ALLOWED_KINDS == ("pdf", "note", "link")
    assert (C.AI_ADJUST_MIN, C.AI_ADJUST_MAX) == (0.5, 2.0)


# ---------- 规则 3：flows §7.1 养成常量逐条对账 ----------

def test_gamification_constants_match_flows_7_1() -> None:
    assert C.EXP_PER_POINT == 10
    assert C.EXP_PER_KEEP == 2
    assert C.LEVEL_THRESHOLDS == (100, 250, 500, 900, 1400, 2000, 2800, 3800, 5000)
    assert C.MEMORY_PER_POINT == 2
    assert C.LOGIC_PER_QUIZ == 4
    assert C.FOCUS_PER_DAY == 5
    assert len(C.BADGE_RULES) == 8
    assert set(C.BADGE_RULES) == {
        "first_master", "master_10", "master_50", "master_100",
        "streak_7", "check_pass_50", "review_keep_20", "goal_done",
    }


def test_level_progress_formula_per_flows() -> None:
    assert C.level_progress(0) == (1, 0.0)
    assert C.level_progress(99) == (1, 0.99)
    assert C.level_progress(100) == (2, 0.0)      # 恰达 L2 阈值
    assert C.level_progress(175) == (2, 0.5)      # (175-100)/(250-100)
    assert C.level_progress(5000) == (10, 1.0)    # L10 封顶
    assert C.level_progress(99999) == (10, 1.0)


# ---------- 规则 1/2/4：.env 引导与 Settings ----------

def test_settings_has_no_business_overrides() -> None:
    fields = set(Settings.model_fields)
    assert fields == {
        "ai_backend", "ai_api_key", "ai_base_url", "ai_model",
        "data_dir", "port", "vapid_public_key", "vapid_private_key", "cookie_secret",
    }
    for business in ("idle_ms", "strong_ms", "exp_per_point", "forget_baseline"):
        assert business not in fields


def test_env_bootstrap_rebuilds_with_cookie_secret(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("COOKIE_SECRET", raising=False)
    target = tmp_path / ".env"
    example = REPO_ROOT / ".env.example"
    p1 = ensure_env_file(target, example)
    text1 = p1.read_text(encoding="utf-8")
    assert "COOKIE_SECRET=" in text1
    secret = [ln for ln in text1.splitlines() if ln.startswith("COOKIE_SECRET=")][0].split("=", 1)[1]
    assert len(secret) == 64 and all(ch in "0123456789abcdef" for ch in secret)
    # 幂等：已存在不再生成（重启密钥不变）
    ensure_env_file(target, example)
    assert target.read_text(encoding="utf-8") == text1


def test_blank_data_dir_falls_back_to_repo_data(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("DATA_DIR=\nPORT=8787\n", encoding="utf-8")
    s = Settings(_env_file=str(env))
    assert s.data_dir == REPO_ROOT / "data"


def test_ai_backend_enum(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("AI_BACKEND=LOCAL\n", encoding="utf-8")
    assert Settings(_env_file=str(env)).ai_backend == "LOCAL"
    env.write_text("AI_BACKEND=CLOUD\n", encoding="utf-8")
    assert Settings(_env_file=str(env)).ai_backend == "CLOUD"
    env.write_text("AI_BACKEND=cLOUD\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        Settings(_env_file=str(env))  # 大小写严格（B7 统一大写口径）


def test_main_uses_settings_data_dir() -> None:
    from app import main as m
    assert m.DATA_DIR == Path(config_mod.settings.data_dir)
    assert m.PORT == config_mod.settings.port
    assert m.HOST == "127.0.0.1"


def test_real_env_file_created_on_import() -> None:
    # 模块导入时已执行 ensure_env_file()：仓库根 .env 存在且含 COOKIE_SECRET
    assert config_mod.ENV_FILE.exists()
    assert "COOKIE_SECRET=" in config_mod.ENV_FILE.read_text(encoding="utf-8")
    assert config_mod.settings.cookie_secret != ""
