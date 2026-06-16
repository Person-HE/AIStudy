import pytest
from app.agents.base import BaseAgent
from app.agents.shared.context import AgentContext
from app.agents.shared.state import CompanionStatus, CompanionState


def test_companion_status_enum():
    assert CompanionStatus.PLANNING == "PLANNING"
    assert CompanionStatus.DONE == "DONE"
    assert len(CompanionStatus) == 8


def test_base_agent_is_abstract():
    with pytest.raises(TypeError):
        BaseAgent()


@pytest.mark.asyncio
async def test_agent_context_creation():
    context = AgentContext(
        user_profile=None,
        kb_nodes=[],
        current_node=None,
        learning_history=[],
        assessment_history=[],
        qa_history=[],
        behavior_summary={},
        rag_context=[],
        companion_state=None,
    )
    assert context.user_profile is None
    assert context.kb_nodes == []
