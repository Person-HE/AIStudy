"""T-066 记录域红线自检（06-records-domain.md T-066：脚本+测试扩展，constitution 一.7、二.9）。

映射表（规则→探测器落点）：
- rule 1 无货币化/抽奖/扭蛋→rec-no-gacha-monetize（域源关键词扫描，注释自述豁免）；
- 对战/排名字符串 0→rec-no-pvp-words（单人本地无竞争面，域源文本扫描）；
- exp 失败隔离有测试→rec-exp-isolation-tested（test_exp_failure 用例+记录账断言在位）；
- 常量表不可 env 覆盖→rec-const-cannot-env（flows §7.1 八常量在位+constants.py 无 env 面）。
- 验收：对真实仓库 0 命中（经济系统 0 命中—— одну/detector 各给出负例）。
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
    """验收：记录/养成四探测器对真实仓库 0 命中（一.7 经济系统 0 出现）。"""
    assert sc.scan_records() == []


def test_detector_monetize_keyword(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """rec-no-gacha-monetize：扭蛋/抽奖/付费关键词亮灯；合规文件 0 命中。"""
    bad = tmp_path / "records"
    bad.mkdir()
    (bad / "extra.py").write_text("PRIZE_POOL = \"扭蛋 池\"\n# 注释不算实现\n", encoding="utf-8")
    monkeypatch.setattr(sc, "REC_BACKEND_DIRS", (bad,))
    hits = sc.scan_records()
    assert any(h.startswith("rec-no-gacha-monetize") and "extra.py" in h for h in hits), hits

    ok = tmp_path / "okds"
    ok.mkdir()
    (ok / "clean.py").write_text(
        "# 红线声明：不做扭蛋/抽奖/货币化（注释自述不算实现）\n"
        "RATE = pm / cd\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "REC_BACKEND_DIRS", (ok,))
    hits = sc.scan_records()
    assert not any(h.startswith("rec-no-gacha-monetize") for h in hits), hits


def test_detector_pvp_words(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """rec-no-pvp-words：排名/超越/PvP 文案亮灯；单人语汇 0 命中。"""
    bad = tmp_path / "records"
    bad.mkdir()
    (bad / "m.py").write_text("TITLE = \"排位赛\"\n", encoding="utf-8")
    monkeypatch.setattr(sc, "REC_BACKEND_DIRS", (bad,))
    hits = sc.scan_records()
    assert any(h.startswith("rec-no-pvp-words") and "m.py" in h for h in hits), hits

    ok = tmp_path / "okds"
    ok.mkdir()
    (ok / "clean.py").write_text("// 无排名/超越类文案（红线注释豁免）\nconst grade = 3\n", encoding="utf-8")
    monkeypatch.setattr(sc, "REC_BACKEND_DIRS", (ok,))
    hits = sc.scan_records()
    assert not any(h.startswith("rec-no-pvp-words") for h in hits), hits


def test_detector_exp_isolation_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """rec-exp-isolation-tested：缺隔离用例/缺记录账断言分别亮灯；齐备文件 0 命中。"""
    bad = tmp_path / "test_achievement.py"
    bad.write_text("def test_other():\n    assert True\n", encoding="utf-8")
    monkeypatch.setattr(sc, "REC_EXP_ISOLATION_TEST", bad)
    hits = sc.scan_records()
    assert any(
        h.startswith("rec-exp-isolation-tested") and "test_exp_failure" in h for h in hits
    ), hits
    assert any(h.startswith("rec-exp-isolation-tested") and "记录账" in h for h in hits), hits

    ok = tmp_path / "test_achievement.py"
    ok.write_text(
        "def test_exp_failure_keeps_mastered_state():\n"
        "    rec_rows = []  # 记录账不受 exp 故障影响\n"
        "    assert rec_rows != []\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "REC_EXP_ISOLATION_TEST", ok)
    hits = sc.scan_records()
    assert not any(h.startswith("rec-exp-isolation-tested") for h in hits), hits


def test_detector_constants_env_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """rec-const-cannot-env：常量缺失/env 面亮灯；冻结表 0 命中。"""
    bad = tmp_path / "constants.py"
    bad.write_text(
        "EXP_PER_POINT = os.getenv('EXP_PER_POINT', 10)  # env 可覆盖 → 破坏 R8\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "REC_CONSTANTS_FILE", bad)
    hits = sc.scan_records()
    assert any(h.startswith("rec-const-cannot-env") and "getenv" in h for h in hits), hits
    assert any(
        h.startswith("rec-const-cannot-env") and "LEVEL_THRESHOLDS" in h for h in hits
    ), hits  # 缺失常量补亮灯

    ok = tmp_path / "constants.py"
    ok.write_text(
        "# 养成常量（flows §7.1；R8 不可 env 覆盖）\n"
        "EXP_PER_POINT = 10\n"
        "EXP_PER_KEEP = 2\n"
        "LEVEL_THRESHOLDS = (100, 250)\n"
        "MEMORY_PER_POINT = 2\n"
        "LOGIC_PER_QUIZ = 4\n"
        "FOCUS_PER_DAY = 5\n"
        "ATTRIBUTE_MAX = 100\n"
        "BADGE_RULES = {}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "REC_CONSTANTS_FILE", ok)
    hits = sc.scan_records()
    assert not any(h.startswith("rec-const-cannot-env") for h in hits), hits
