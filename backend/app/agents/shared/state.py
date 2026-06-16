from enum import Enum
from typing import Optional

from typing_extensions import TypedDict


class CompanionStatus(str, Enum):
    PLANNING = "PLANNING"
    LEARNING = "LEARNING"
    ASSESSING = "ASSESSING"
    GAP_FILLING = "GAP_FILLING"
    SUMMARY = "SUMMARY"
    NOTE_CREATION = "NOTE_CREATION"
    NOTE_REVIEW = "NOTE_REVIEW"
    SETTLEMENT = "SETTLEMENT"
    DONE = "DONE"


class CompanionState(TypedDict, total=False):
    user_id: str
    kb_id: str
    current_node_id: Optional[str]
    status: CompanionStatus
    discipline_score: int
    last_feedback: str
    current_focus: str
    daily_plan: Optional[dict]
    learning_path: Optional[dict]
    micro_goals: Optional[list]
    learning_cards: Optional[list]
    qa_history: Optional[list]
    assessment_score: Optional[float]
    assessment_mode: Optional[str]
    assessment_details: Optional[dict]
    assessment_session_id: Optional[str]
    gap_nodes: Optional[list]
    gap_fill_count: int
    learning_summary: Optional[str]
    user_note: Optional[str]
    note_review: Optional[dict]
    note_review_count: int
    behavior_logs: Optional[list]
    combo_count: int
    time_spent: int
