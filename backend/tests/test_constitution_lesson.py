"""T-048 学域红线自检（04-learning-domain.md T-048：脚本+测试扩展）。

映射表（规则→测试落点）：
- 全域 0 命中（真实仓库扫描）。
- 注册表条目=清单：LESSON_SIDE_KEYS 即 IDEMPOTENT_SIDES 全部 lesson- 前缀键
  （无未登记副作用——交互规范 §5 权威清单逐字落位）。
- 六探测器逐例反证（tmp 文件 + monkeypatch 注入扫描路径，.red 灯亮即探测器有效）：
  registry 缺项 / 读路径 await 生成 / 越界回执写库 / 内容区动效 / chat 白名单外动效 /
  密钥载荷入 prompt 面。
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
    hits = sc.scan_lesson()
    assert hits == []


def test_registry_entries_equal_documented_list():
    reg = sc._load_idempotent()
    keys = {s.key for s in reg.IDEMPOTENT_SIDES}
    lesson_prefixed = sorted(k for k in keys if k.startswith("lesson-"))
    assert sorted(reg.LESSON_SIDE_KEYS) == lesson_prefixed  # 无未登记 lesson 副作用
    assert "me-first-visit-create-user" in keys  # 全局面条目共存（/me 首访）


@pytest.fixture()
def tmp_scan_dir(tmp_path: Path):
    d = tmp_path / "scant"
    d.mkdir()
    return d


def test_detector_registry_missing_entry(tmp_scan_dir: Path, monkeypatch: pytest.MonkeyPatch):
    fake = tmp_scan_dir / "idempotent.py"
    fake.write_text(
        "from dataclasses import dataclass\n"
        "@dataclass(frozen=True)\n"
        "class IdempotentSideEffect:\n"
        "    key: str\n"
        "    endpoint: str\n"
        "    description: str\n"
        "IDEMPOTENT_SIDES = frozenset({\n"
        "    IdempotentSideEffect('lesson-status-implicit-migrate', 'GET /points/{lp_id}/lesson', 'x'),\n"
        "    IdempotentSideEffect('me-first-visit-create-user', 'GET /me', 'y'),\n"
        "})\n"
        "LESSON_SIDE_KEYS = frozenset({'lesson-status-implicit-migrate'})\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "LEARN_IDEMPOTENT_FILE", fake)
    hits = sc.scan_lesson()
    assert any(h.startswith("learn-side-effect-registry") and "lesson-enqueue-media" in h for h in hits), hits


def test_detector_unregistered_lesson_key(tmp_scan_dir: Path, monkeypatch: pytest.MonkeyPatch):
    """新副作用只进 IDEMPOTENT_SIDES 不进 LESSON_SIDE_KEYS = 越权副作用。"""
    fake = tmp_scan_dir / "idempotent2.py"
    fake.write_text(
        "class IdempotentSideEffect:\n"
        "    def __init__(self, key, endpoint, description):\n"
        "        self.key = key\n"
        "        self.endpoint = endpoint\n"
        "        self.description = description\n"
        "IDEMPOTENT_SIDES = frozenset({\n"
        "    IdempotentSideEffect('lesson-enqueue-media', 'GET /points/{lp_id}/lesson', 'x'),\n"
        "    IdempotentSideEffect('lesson-fresh-cache-write', 'GET /points/{lp_id}/lesson', '越权'),\n"
        "})\n"
        "LESSON_SIDE_KEYS = frozenset({'lesson-enqueue-media'})\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "LEARN_IDEMPOTENT_FILE", fake)
    hits = sc.scan_lesson()
    assert any(h.startswith("learn-side-effect-registry") and "lesson-fresh-cache-write" in h for h in hits), hits


def test_detector_read_path_awaits_generation(tmp_scan_dir: Path, monkeypatch: pytest.MonkeyPatch):
    fake = tmp_scan_dir / "service.py"
    fake.write_text(
        "async def get_lesson(lp_id):\n"
        "    await handle_gen_video(lp_id)\n"
        "    return {}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "LEARN_SERVICE_FILE", fake)
    hits = sc.scan_lesson()
    assert any(h.startswith("learn-read-no-media-gen") for h in hits), hits


def test_detector_outscope_writes_conversation(tmp_scan_dir: Path, monkeypatch: pytest.MonkeyPatch):
    fake = tmp_scan_dir / "qa.py"
    fake.write_text(
        "def _out_of_scope_frame(lp_id, q):\n"
        '    sql = "INSERT INTO ai_conversation"\n'
        "    return {'code': 'OUT_OF_KB_SCOPE'}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "LEARN_QA_FILE", fake)
    hits = sc.scan_lesson()
    assert any(h.startswith("learn-qa-outscope-write-guard") for h in hits), hits


def test_detector_content_zone_animates(tmp_scan_dir: Path, monkeypatch: pytest.MonkeyPatch):
    fake = tmp_scan_dir / "ContentBlock.vue"
    fake.write_text("<style>\n@keyframes pulse { from { opacity: 1; } }\n</style>\n", encoding="utf-8")
    monkeypatch.setattr(sc, "LEARN_FRONT_CONTENT", (fake,))
    hits = sc.scan_lesson()
    assert any(h.startswith("learn-content-no-anim") for h in hits), hits


def test_detector_chat_anim_allowlist(tmp_scan_dir: Path, monkeypatch: pytest.MonkeyPatch):
    bad = tmp_scan_dir / "SSEChat_BAD.vue"
    bad.write_text("<style>\n@keyframes spin-loop { to { transform: rotate(1turn); } }\n"
                   "animation: spin-loop 2s linear infinite;\n</style>\n", encoding="utf-8")
    monkeypatch.setattr(sc, "LEARN_FRONT_CHAT", (bad,))
    hits = sc.scan_lesson()
    assert any(h.startswith("learn-chat-anim-allowlist") and "spin-loop" in h for h in hits), hits

    ok = tmp_scan_dir / "SSEChat_OK.vue"
    ok.write_text(
        "<style>\n@keyframes ssechat-blink { 50% { opacity: 0; } }\n"
        "animation: ssechat-blink 1s step-end infinite;\n</style>\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "LEARN_FRONT_CHAT", (ok,))
    assert sc.scan_lesson() == [], sc.scan_lesson()


def test_detector_secret_face_in_prompt(tmp_scan_dir: Path, monkeypatch: pytest.MonkeyPatch):
    fake = tmp_scan_dir / "qa2.py"
    fake.write_text(
        'PROMPT = "请回答：API_KEY = sk-xxxx 放在哪一处比较合适？"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(sc, "LEARN_QA_FILE", fake)
    hits = sc.scan_lesson()
    assert any(h.startswith("learn-secret-no-prompt") for h in hits), hits


def test_detector_sse_token_frame_not_secret(tmp_scan_dir: Path, monkeypatch: pytest.MonkeyPatch):
    """SSE 帧名 `event: token` 不得被当成密钥载荏述诬（撞名豁免口径）。"""
    fake = tmp_scan_dir / "qa3.py"
    fake.write_text('FRAME = "event: token\\ndata: delta_ok\\n\\n"\n', encoding="utf-8")
    monkeypatch.setattr(sc, "LEARN_QA_FILE", fake)
    assert sc.scan_lesson() == []
