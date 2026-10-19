"""check schema（T-051；契约 §6 字段级）。

- 开检请求：{mode?}（mode Literal 四值——非法值 422 #1，全局校验口径）。
- 决策点⑤ schema（ModePlan）：AI 输出 mode + 按模式的内容体：
  socratic/feynman→opening；quiz→questions；game→game_type+questions。
  answer_index 为判定键，**只存服务端 check_session.content，不下发客户端**（契约 §6 注）。
- 开检响应：{check_id, mode, mode_source, content}——content 为公开面（已剥判定键）。
"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field
from typing_extensions import Literal

from app.config.constants import CHECK_TURN_MAX

CheckMode = Literal["socratic", "feynman", "quiz", "game"]
GAME_TYPES = Literal["quiz_fruit", "match"]
MODE_SOURCE = Literal["ai", "user"]
CHECK_STATUSES = Literal["running", "finished", "aborted"]
CHECK_RESULTS = Literal["mastered", "not_mastered"]


class CheckStartIn(BaseModel):
    mode: Optional[CheckMode] = None


class TurnIn(BaseModel):
    """turns 请求体（契约 §6：{content:str(1..2000)}——B17.9 同构，非 {message}）。"""

    content: str = Field(min_length=1, max_length=CHECK_TURN_MAX)


class AnswerIn(BaseModel):
    """answers 请求体（契约 §6：{qid, answer_index}——B17.7，非 {question_id, payload}）。"""

    qid: str = Field(min_length=1)
    answer_index: int = Field(ge=0)


class CompleteIn(BaseModel):
    """complete 请求体（契约 §6：{final_answer?:str}——对话类终局补充入 transcript）。"""

    final_answer: Optional[str] = Field(default=None, max_length=CHECK_TURN_MAX)


class JudgeSignalsOut(BaseModel):
    """AI 终局判定信号输出（前两字段为判定依据；turns/latency_ms 由服务端实测覆写）。"""

    consistency: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    recall_completeness: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    turns: Optional[int] = Field(default=None, ge=0)
    latency_ms: Optional[int] = Field(default=None, ge=0)


class JudgeSignals(BaseModel):
    """judge_signals 留痕终形态（B12：恰四字段——domain-model §2）。"""

    consistency: float = Field(ge=0.0, le=1.0)
    recall_completeness: float = Field(ge=0.0, le=1.0)
    turns: int = Field(ge=0)
    latency_ms: int = Field(ge=0)


class JudgeResult(BaseModel):
    """决策点⑥结构化输出（purpose=judge + schema 强制——constitution 二.3）。"""

    result: Literal["mastered", "not_mastered"]
    judge_signals: JudgeSignalsOut
    judge_summary: str = Field(min_length=1)


class ModeQuestion(BaseModel):
    """AI 产出的题集项（含判定键；落库保留、响应剥除）。"""

    qid: str = Field(min_length=1)
    stem: str = Field(min_length=1)
    options: list[str] = Field(min_length=2)
    answer_index: int = Field(ge=0)


class ModePlan(BaseModel):
    """AI 决策点⑤结构化输出（purpose=judge；constitution 二.3 判定类必须带 schema）。"""

    mode: CheckMode
    opening: Optional[str] = None
    game_type: Optional[GAME_TYPES] = None
    questions: Optional[list[ModeQuestion]] = None


class CheckStartOut(BaseModel):
    check_id: int
    mode: CheckMode
    mode_source: MODE_SOURCE
    content: dict[str, Any]
