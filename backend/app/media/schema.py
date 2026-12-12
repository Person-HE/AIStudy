"""讲解内容与分镜的结构化 schema（知识类型驱动——《知识类型驱动的讲解内容设计方案》落地）。

- KnowledgeType：八类产品知识类型（收敛自修订布卢姆/加涅/Merrill/盛群力体系）。
- 一个学习点（learning_point）内含多个知识片段（points[]），每条片段独立判定类型并
  携带按类型的 payload——学习页不是单一知识类型，类型粒度在片段级。
- LessonContent：gen_text 产出（mode A，落 learning_point.content）。
- LessonScript：gen_video/gen_animation 产出（mode B），分镜携带视觉语义
  （layout/elements/tone/action/at），渲染器（app.media.renderer）忠实执行。
- schema 校验失败 → AI_OUTPUT_INVALID（call_llm 自动重试 1 次）。
"""
from __future__ import annotations

from enum import Enum
from typing import Literal, Union

from pydantic import BaseModel, Field, model_validator

# --------------------------------------------------------------------------- #
# 知识类型枚举（八类；判别信号见提案 §2）
# --------------------------------------------------------------------------- #
class KnowledgeType(str, Enum):
    FACT = "fact"              # ① 事实型——记提取
    CONCEPT = "concept"        # ② 概念型——正反例划界
    PRINCIPLE = "principle"    # ③ 原理/因果型——因果链传导
    PROCEDURE = "procedure"    # ④ 流程/步骤型——序列与分支
    STRUCTURE = "structure"    # ⑤ 系统/结构型——整体-部分-关系
    FORMULA = "formula"        # ⑥ 公式/推导型——符号→直觉→推导→代入
    COMPARISON = "comparison"  # ⑦ 对比型——维度化辨析
    STRATEGY = "strategy"      # ⑧ 策略/方法型——情境决策（含元认知）


# --------------------------------------------------------------------------- #
# 按类型的 payload 模型（各类型必填字段互不重叠 → smart union 判定确定）
# --------------------------------------------------------------------------- #
class _FactPayload(BaseModel):
    """① 事实型：术语卡结构——定义/词源/锚定例子/易混警示/记忆钩。"""
    definition: str = Field(min_length=1, max_length=200)
    origin: str | None = Field(default=None, max_length=200)
    example: str | None = Field(default=None, max_length=200)
    confusion: str | None = Field(default=None, max_length=200)
    memory_hook: str | None = Field(default=None, max_length=120)


class _ConceptPayload(BaseModel):
    """② 概念型：定义 + 本质特征 + 正例集 + 反例集（无反例 = 边界模糊）。"""
    definition: str = Field(min_length=1, max_length=200)
    features: list[str] = Field(min_length=1, max_length=5)
    positives: list[str] = Field(min_length=1, max_length=4)
    negatives: list[str] = Field(min_length=1, max_length=3)
    why: str | None = Field(default=None, max_length=200)


class _PrinciplePayload(BaseModel):
    """③ 原理型：现象悬念 + 因果链逐环（中间环节不省略）+ 证据 + 反直觉澄清 + 预测。"""
    phenomenon: str = Field(min_length=1, max_length=200)
    causal_chain: list[str] = Field(min_length=2, max_length=5)
    evidence: str | None = Field(default=None, max_length=200)
    misconception: str | None = Field(default=None, max_length=200)
    prediction: str | None = Field(default=None, max_length=200)


class _StepItem(BaseModel):
    action: str = Field(min_length=1, max_length=60)   # 做什么
    how: str = Field(min_length=1, max_length=200)     # 怎么做
    why_here: str | None = Field(default=None, max_length=120)  # 为什么在这一步
    pitfall: str | None = Field(default=None, max_length=120)   # 易错点


class _ProcedurePayload(BaseModel):
    """④ 流程型：总览 + 每步四问 + 分支 + 完成判定 + 完整示例。"""
    overview: str = Field(min_length=1, max_length=200)
    steps: list[_StepItem] = Field(min_length=2, max_length=8)
    branches: list[str] | None = Field(default=None, max_length=4)
    done_criteria: str | None = Field(default=None, max_length=120)
    example: str | None = Field(default=None, max_length=200)


class _PartItem(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    where: str | None = Field(default=None, max_length=120)     # 在哪/长什么样
    function: str = Field(min_length=1, max_length=120)         # 干什么


class _StructurePayload(BaseModel):
    """⑤ 结构型：整体一句话 + 部件三要素 + 部件间关系 + 整体运作。"""
    whole: str = Field(min_length=1, max_length=200)
    parts: list[_PartItem] = Field(min_length=2, max_length=8)
    relations: list[str] = Field(min_length=1, max_length=5)
    operation: str | None = Field(default=None, max_length=200)


class _SymbolItem(BaseModel):
    sym: str = Field(min_length=1, max_length=20)
    meaning: str = Field(min_length=1, max_length=120)
    unit: str | None = Field(default=None, max_length=20)


class _DerivStep(BaseModel):
    eq: str = Field(min_length=1, max_length=120)      # 该步等式
    why: str = Field(min_length=1, max_length=120)     # 该步为什么合法


class _FormulaPayload(BaseModel):
    """⑥ 公式型：公式 + 符号含义表 + 直觉翻译 + 分步推导（每步注依据）+ 例题 + 适用条件。"""
    formula: str = Field(min_length=1, max_length=120)
    symbols: list[_SymbolItem] = Field(min_length=1, max_length=8)
    intuition: str | None = Field(default=None, max_length=200)
    derivation: list[_DerivStep] = Field(default_factory=list, max_length=8)
    example: str | None = Field(default=None, max_length=200)
    conditions: str | None = Field(default=None, max_length=120)


class _DimItem(BaseModel):
    dim: str = Field(min_length=1, max_length=40)
    values: list[str] = Field(min_length=2, max_length=4)  # 与 subjects 等长对齐


class _ComparisonPayload(BaseModel):
    """⑦ 对比型：对象列 + 维度行（并行横扫）+ 共同点 + 记忆钩 + 辨析快测。"""
    subjects: list[str] = Field(min_length=2, max_length=4)
    dimensions: list[_DimItem] = Field(min_length=2, max_length=6)
    common: str | None = Field(default=None, max_length=200)
    memory_hook: str | None = Field(default=None, max_length=120)
    quiz: str | None = Field(default=None, max_length=200)


class _StrategyPayload(BaseModel):
    """⑧ 策略型：适用情境 + 策略本体 + 原理背书 + 反面教材 + 迁移提示。"""
    situations: list[str] = Field(min_length=1, max_length=4)
    steps: list[str] = Field(min_length=1, max_length=6)
    rationale: str | None = Field(default=None, max_length=200)
    antipattern: str | None = Field(default=None, max_length=200)
    transfer: str | None = Field(default=None, max_length=200)


_TypePayload = Union[
    _FactPayload, _ConceptPayload, _PrinciplePayload, _ProcedurePayload,
    _StructurePayload, _FormulaPayload, _ComparisonPayload, _StrategyPayload,
]

_PAYLOAD_BY_TYPE: dict[KnowledgeType, type[BaseModel]] = {
    KnowledgeType.FACT: _FactPayload,
    KnowledgeType.CONCEPT: _ConceptPayload,
    KnowledgeType.PRINCIPLE: _PrinciplePayload,
    KnowledgeType.PROCEDURE: _ProcedurePayload,
    KnowledgeType.STRUCTURE: _StructurePayload,
    KnowledgeType.FORMULA: _FormulaPayload,
    KnowledgeType.COMPARISON: _ComparisonPayload,
    KnowledgeType.STRATEGY: _StrategyPayload,
}


class _Point(BaseModel):
    """学习点内单条知识片段：heading + 类型判定 + 主讲解段 + 按类型 payload。"""
    heading: str = Field(min_length=1, max_length=60)
    knowledge_type: KnowledgeType
    body: str = Field(min_length=1, max_length=800)
    payload: _TypePayload

    @model_validator(mode="after")
    def _payload_matches_type(self) -> "_Point":
        expected = _PAYLOAD_BY_TYPE[self.knowledge_type]
        if type(self.payload) is not expected:
            raise ValueError(
                f"payload 类型 {type(self.payload).__name__} 与 knowledge_type="
                f"{self.knowledge_type.value} 不匹配"
            )
        return self


class LessonContent(BaseModel):
    """gen_text 落库口径（learning_point.content JSON）。"""
    title: str = Field(min_length=1, max_length=80)
    overview: str = Field(min_length=1, max_length=400)
    points: list[_Point] = Field(min_length=1, max_length=8)
    summary: str = Field(min_length=1, max_length=400)


# --------------------------------------------------------------------------- #
# 分镜 schema（mode B）：视觉语义显式化——渲染器只执行，不再猜测
# --------------------------------------------------------------------------- #
class _Element(BaseModel):
    """画面元素：kind 决定绘制基元，tone 决定语义色，action 决定动作，at 决定入场时刻。"""
    kind: Literal[
        "card", "node", "arrow", "list", "table", "venn", "timeline", "formula", "badge",
        "cells", "pointer",
    ]
    label: str = Field(min_length=1, max_length=60)
    sub: str | None = Field(default=None, max_length=120)
    tone: Literal["primary", "accent", "success", "danger", "muted"] = "primary"
    action: Literal["enter", "grow", "pulse", "strike", "swap"] = "enter"
    at: float = Field(default=0.0, ge=0.0, le=12.0)


class _Scene(BaseModel):
    """分镜：layout 选择由知识点类型策略约束（提案 §4）；narr 为口播稿，不与画面重复。"""
    idx: int = Field(ge=1)
    layout: Literal["focus", "pair", "chain", "grid", "stack", "timeline"]
    title: str = Field(min_length=1, max_length=60)
    narr: str = Field(min_length=1, max_length=220)
    seconds: float = Field(default=5.0, ge=3.0, le=12.0)
    elements: list[_Element] = Field(default_factory=list, max_length=10)
    note: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _at_within_scene(self) -> "_Scene":
        for el in self.elements:
            if el.at > self.seconds:
                raise ValueError(f"元素 {el.label!r} 入场时刻 at={el.at} 超出场景时长 {self.seconds}")
        return self


class LessonScript(BaseModel):
    """gen_video/gen_animation 渲染输入；总时长 ≤180s（Brame 分块原则）。"""
    scenes: list[_Scene] = Field(min_length=2, max_length=8)

    @model_validator(mode="after")
    def _idx_sequential_and_budget(self) -> "LessonScript":
        for i, sc in enumerate(self.scenes, start=1):
            if sc.idx != i:
                raise ValueError("scenes.idx 必须从 1 连续递增")
        total = sum(sc.seconds for sc in self.scenes)
        if total > 180.0:
            raise ValueError(f"分镜总时长 {total}s 超出 180s 预算")
        return self


__all__ = [
    "KnowledgeType",
    "LessonContent",
    "LessonScript",
    "_Element",
    "_Scene",
    "_Point",
]
