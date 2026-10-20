"""monitoring schema（T-082/T-083，契约 §9 反序列化管网）：422 #1 由 pydantic 承担。

契约体：POST /monitoring/focus {trigger:"idle"|"switch_tab", duration_ms:int, page_path:str}
（B19：非 state/observed_ms 命名——严格 §9 字段；trigger 枚举外→422 #1，T-087 断言口径）。

MonitorOut 是决策点⑧的 AI 结构化输出 schema（constitution 二.3：判定/决策类强制 schema）：
- 强介入分支的 AI 只做「popup|minigame 二选一」（T-082 rule 3b）——schema 收紧到两值，
  AI 输出 none/hint 会解析失败 → llm 层 #23 → service 本地降级 popup（R1-B8 降级规则）。
- game 为 minigame 出题（B8：决策点⑧ AI 出题入 game 字段；payload 三键 question/options/answer_index，
  介入游戏非检会话、不写 check_session——契约 §9 单列规则）。
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel


class FocusIn(BaseModel):
    trigger: Literal["idle", "switch_tab"]
    duration_ms: int
    page_path: str


class GamePayload(BaseModel):
    question: str
    options: list[str]
    answer_index: int


class GameOut(BaseModel):
    game_type: Literal["quiz_fruit", "match"]
    payload: GamePayload


class MonitorOut(BaseModel):
    """决策点⑧ LLM 结构化输出（purpose=monitor）。"""

    action: Literal["popup", "minigame"]
    reason: str
    game: Optional[GameOut] = None
