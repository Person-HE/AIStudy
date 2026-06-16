from abc import ABC, abstractmethod
from pathlib import Path

from app.agents.shared.context import AgentContext
from app.core.llm import call_llm, call_llm_json, get_llm, _get_field, _get_list_field


class BaseAgent(ABC):
    name: str = ""
    description: str = ""

    def __init__(self):
        self.model: str | None = None

    async def _get_model(self) -> str:
        if self.model is None:
            self.model = await get_llm(self.name)
        return self.model

    @abstractmethod
    async def execute(self, context: AgentContext, **kwargs) -> dict:
        pass

    def _load_prompt(self) -> str:
        prompt_path = Path(__file__).parent / "shared" / "prompts" / f"{self.name}.md"
        if prompt_path.exists():
            return prompt_path.read_text(encoding="utf-8")
        return ""

    async def _call_llm(self, messages: list[dict], temperature: float = 0.7) -> str:
        model = await self._get_model()
        return await call_llm(model, messages, temperature)

    async def _call_llm_json(self, messages: list[dict], temperature: float = 0.3) -> dict:
        model = await self._get_model()
        return await call_llm_json(model, messages, temperature)
