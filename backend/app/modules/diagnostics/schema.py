"""diagnostics 请求/响应与 AI 结构模型（T-021 规则 1/3/4；T-022 规则 1/3）。

- TurnDecision：AI 决策点①（diagnose 对话）结构化输出——追问或出题，
  schema 必带（constitution 二.3；DIAGNOSE ∈ JUDGE_PURPOSES，T-007 强制）。
- LevelAssessment：AI 决策点②（水平评估）输出；score 锁 0..1
  （domain-model §2 diagnostic_result.score 量化评估值，B4 修正：非 0~100）。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class StartIn(BaseModel):
    goal_text: str = Field(max_length=1000)  # 空/纯空白→#6（service 表单级拦截）


class TurnIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)  # 契约 §2 请求体


class TestAnswerIn(BaseModel):
    qid: str
    answer: str


class CompleteIn(BaseModel):
    test_answers: list[TestAnswerIn]


class TestItem(BaseModel):
    """契约 §2 测试题三元组：{qid, stem, options:[str]}，≤10 题（AI 生成，无本地组卷）。"""

    qid: str
    stem: str
    options: list[str]


class TurnDecision(BaseModel):
    kind: Literal["question", "test_ready"]
    question: str
    test: list[TestItem] = Field(default_factory=list)


class LevelAssessment(BaseModel):
    level_assess: str
    score: float = Field(ge=0, le=1)
    advice: str


__all__ = [
    "StartIn",
    "TurnIn",
    "CompleteIn",
    "TestAnswerIn",
    "TestItem",
    "TurnDecision",
    "LevelAssessment",
]
