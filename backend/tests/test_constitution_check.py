"""T-059 检域红线自检（05-checking-domain.md T-059：脚本+测试扩展）。

映射表（规则→测试落点）：
- rule 1 核查项→五探测器逐条 + 真实仓库 0 命中（验收 1）：
  chk-judge-schema（判定必经 schema+judge_summary 可查）/ chk-migrate-whitelist（迁移
  单点白名单）/ chk-signals-triple（四字段缺失不 mastered 三重闸：prompt 断言句+
  schema Optional+#28 收口）/ chk-no-gamification（四模式零积分货币数值）/ 
  chk-hint-cooldown-const（hint 冷却取常量表，R8 不可配）。
- 验收 2：judge.txt 断言句逐字（「必须输出 judge_signals 四字段与 judge_summary」）。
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
    """验收 1：检域五探测器对真实仓库 0 命中。"""
    assert sc.scan_check() == []


def test_judge_prompt_carries_exact_assertion_sentence():
    """验收 2：judge prompt 含逐字断言句（任一改写都会亮灯）。"""
    assert sc.CHECK_JUDGE_PROMPT.exists()
    text = sc.CHECK_JUDGE_PROMPT.read_text(encoding="utf-8", errors="ignore")
    assert sc.JUDGE_SIGNALS_SENTENCE in text


def test_detector_judge_missing_schema(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake = tmp_path / "complete.py"
    fake.write_text(
        "async def complete_check(cid, final):\n"
        "    resp = await call_llm(Purpose.JUDGE, [{'role': 'user', 'content': p}])\n"
        "    return resp\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "CHECK_COMPLETE_FILE", fake)
    hits = sc.scan_check()
    assert any(h.startswith("chk-judge-schema") and "schema=JudgeResult" in h for h in hits), hits
    assert any(h.startswith("chk-judge-schema") and "judge_summary" in h for h in hits), hits
    # 判定 schema 常量面：缺 #28 收口同样在三元组闸里亮（因 CHECK_COMPLETE_FILE 内容载入）
    assert any(h.startswith("chk-signals-triple") and "JUDGE_SIGNAL_MISSING" in h for h in hits), hits


def test_detector_direct_lp_update(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """检域出现绕开 status_machine 的 LP 迁移 SQL → 亮灯。"""
    fake_dir = tmp_path / "check"
    fake_dir.mkdir()
    (fake_dir / "extra.py").write_text(
        'SQL = "UPDATE learning_point SET status = \'已掌握\' WHERE id = :lp"\n'
        "from app.config.constants import CHECK_TURN_MAX, HINT_COOLDOWN_MS\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "CHECK_DIR", fake_dir)
    hits = sc.scan_check()
    assert any(h.startswith("chk-migrate-whitelist") and "extra.py" in h for h in hits), hits


def test_detector_signals_prompt_missing_sentence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake = tmp_path / "judge.txt"
    fake.write_text("任务二：终局判定……请输出 JSON。", encoding="utf-8")
    monkeypatch.setattr(sc, "CHECK_JUDGE_PROMPT", fake)
    hits = sc.scan_check()
    assert any(h.startswith("chk-signals-triple") and "judge prompt 缺断言句" in h for h in hits), hits


def test_detector_signals_schema_not_optional(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake = tmp_path / "schema.py"
    fake.write_text(
        "class JudgeSignalsOut(BaseModel):\n"
        "    consistency: float\n"  # 非 Optional → 缺信号面无法表达 → R2 闸被绕
        "    recall_completeness: Optional[float] = None\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "CHECK_SCHEMA_FILE", fake)
    hits = sc.scan_check()
    assert any(
        h.startswith("chk-signals-triple") and "consistency" in h and "Optional" in h for h in hits
    ), hits


def test_detector_signals_missing_28(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake = tmp_path / "complete.py"
    fake.write_text(
        "async def complete_check(cid, final):\n"
        "    resp = await call_llm(Purpose.JUDGE, [{'role': 'user', 'content': p}], schema=JudgeResult)\n"
        '    db.execute("UPDATE check_session SET judge_summary = :s, status = \'finished\'")\n'
        "    return resp\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "CHECK_COMPLETE_FILE", fake)
    hits = sc.scan_check()
    assert any(h.startswith("chk-signals-triple") and "JUDGE_SIGNAL_MISSING" in h for h in hits), hits
    # schema/summary 判定面自洽：detector#1 不因该文件亮（结构化+落库皆在）
    assert not any(h.startswith("chk-judge-schema") for h in hits), hits


def test_detector_gamification_currency(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bad = tmp_path / "Check.vue"
    bad.write_text(
        "<template>\n  <p>得分：3 分，积分 +200</p>\n</template>\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "CHECK_FRONT_GAMBLE", (bad,))
    hits = sc.scan_check()
    assert any(h.startswith("chk-no-gamification") for h in hits), hits

    ok = tmp_path / "Check_OK.vue"
    ok.write_text(
        "<template>\n" "  <p>答对了</p>\n" "</template>\n"
        "<script setup>\n"
        "// 无积分货币——仅对错反馈\n"
        "</script>\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "CHECK_FRONT_GAMBLE", (ok,))
    assert sc.scan_check() == []


def test_detector_hint_cooldown_configurable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """hint 冷却既有 settings 面、又字面量重定义 → 亮灯；合规 import 面 0 命中。"""
    bad = tmp_path / "turns.py"
    bad.write_text(
        "from app.config.constants import HINT_COOLDOWN_MS\n"
        "COOLDOWN = settings.hint_cooldown\n"
        "_HINT_COOLDOWN_MS = 600000\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "CHECK_TURNS_FILE", bad)
    hits = sc.scan_check()
    assert any(
        h.startswith("chk-hint-cooldown-const") and "settings" in h for h in hits
    ), hits
    assert any(
        h.startswith("chk-hint-cooldown-const") and "=" in h and "_HINT_COOLDOWN_MS" in h for h in hits
    ), hits

    ok = tmp_path / "turns_ok.py"
    ok.write_text(
        "from app.config.constants import CHECK_TURN_MAX, HINT_COOLDOWN_MS\n"
        "def _cooldown_ok(last):\n"
        "    return last_ms >= HINT_COOLDOWN_MS\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "CHECK_TURNS_FILE", ok)
    assert sc.scan_check() == []
