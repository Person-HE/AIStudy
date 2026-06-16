import json
import logging
import re

import litellm

from app.config import settings

logger = logging.getLogger(__name__)

# Configure litellm to use Agnes AI (OpenAI compatible)
if settings.LLM_API_KEY:
    litellm.api_key = settings.LLM_API_KEY

PRIMARY_MODEL = settings.LLM_PRIMARY_MODEL
FALLBACK_MODEL = settings.LLM_FALLBACK_MODEL

AGENT_MODEL_CONFIG: dict[str, tuple[str, str]] = {
    "orchestrator": (PRIMARY_MODEL, FALLBACK_MODEL),
    "parser": (PRIMARY_MODEL, FALLBACK_MODEL),
    "planner": (PRIMARY_MODEL, FALLBACK_MODEL),
    "teacher": (PRIMARY_MODEL, FALLBACK_MODEL),
    "examiner": (PRIMARY_MODEL, FALLBACK_MODEL),
    "healer": (PRIMARY_MODEL, FALLBACK_MODEL),
    "reviewer": (PRIMARY_MODEL, FALLBACK_MODEL),
    "companion": (PRIMARY_MODEL, FALLBACK_MODEL),
    "guide": (PRIMARY_MODEL, FALLBACK_MODEL),
}

# System prompt suffix to force JSON output
JSON_FORCE_SUFFIX = (
    "\n\nIMPORTANT: You MUST respond with valid JSON only. "
    "No markdown, no explanation, no extra text. "
    "Output pure JSON starting with { or [."
)

MAX_JSON_RETRIES = 3


async def get_llm(agent_name: str) -> str:
    config = AGENT_MODEL_CONFIG.get(agent_name)
    if config is None:
        raise ValueError(f"Unknown agent: {agent_name}")
    return config[0]


def _get_model_name(model: str) -> str:
    """Convert model name for litellm with OpenAI-compatible provider."""
    return f"openai/{model}"


async def call_llm(
    model: str,
    messages: list[dict],
    temperature: float = 0.7,
    max_tokens: int = 4096,
) -> str:
    litellm_model = _get_model_name(model)
    try:
        response = await litellm.acompletion(
            model=litellm_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            api_base=settings.LLM_BASE_URL,
            api_key=settings.LLM_API_KEY,
            timeout=60,
        )
        content = response.choices[0].message.content
        if not content:
            # Handle case where LLM returns tool_calls instead of content
            tool_calls = getattr(response.choices[0].message, 'tool_calls', None)
            if tool_calls:
                content = tool_calls[0].function.arguments if tool_calls else ""
            if not content:
                raise ValueError("LLM returned empty content")
        return content
    except Exception as e:
        logger.warning(f"LLM call failed for model {model}: {e}")
        fallback_model = None
        for primary, fallback in AGENT_MODEL_CONFIG.values():
            if primary == model and fallback != model:
                fallback_model = fallback
                break
        if fallback_model is None:
            raise
        logger.info(f"Retrying with fallback model: {fallback_model}")
        response = await litellm.acompletion(
            model=_get_model_name(fallback_model),
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            api_base=settings.LLM_BASE_URL,
            api_key=settings.LLM_API_KEY,
            timeout=60,
        )
        content = response.choices[0].message.content
        if not content:
            tool_calls = getattr(response.choices[0].message, 'tool_calls', None)
            if tool_calls:
                content = tool_calls[0].function.arguments if tool_calls else ""
            if not content:
                raise ValueError("LLM fallback also returned empty content")
        return content


async def call_llm_json(
    model: str,
    messages: list[dict],
    temperature: float = 0.3,
) -> dict:
    """Call LLM and parse JSON response with automatic retry on failure.
    
    Strategy:
    1. First attempt: original messages + JSON force suffix
    2. On JSON parse failure: retry up to MAX_JSON_RETRIES times
    3. Each retry appends stronger instructions to output valid JSON
    """
    # Inject JSON force instruction into the system message
    enhanced_messages = _inject_json_instruction(messages)

    last_error = None
    raw = ""
    for attempt in range(MAX_JSON_RETRIES):
        try:
            raw = await call_llm(model, enhanced_messages, temperature=temperature)
            if not raw or not raw.strip():
                logger.warning(f"call_llm_json attempt {attempt + 1}: LLM returned empty string")
                if attempt < MAX_JSON_RETRIES - 1:
                    enhanced_messages.append({
                        "role": "user",
                        "content": (
                            "Your previous response was empty. "
                            "Please output valid JSON. Start with { or [."
                        ),
                    })
                    continue
                raise ValueError("LLM returned empty response after retries")
            result = _extract_json(raw)
            # Validate that we got a non-empty result
            if isinstance(result, dict) and not result:
                raise ValueError("LLM returned empty JSON object")
            return result
        except (json.JSONDecodeError, ValueError) as e:
            last_error = e
            logger.warning(
                f"call_llm_json attempt {attempt + 1}/{MAX_JSON_RETRIES} failed: {e}"
            )
            # On retry, add a correction message
            if attempt < MAX_JSON_RETRIES - 1:
                enhanced_messages.append({
                    "role": "assistant",
                    "content": raw[:500] if raw else str(e),
                })
                enhanced_messages.append({
                    "role": "user",
                    "content": (
                        "Your previous response was not valid JSON or was empty. "
                        "Please try again. Output ONLY valid JSON, no other text. "
                        "Start your response with { or [."
                    ),
                })

    raise json.JSONDecodeError(
        f"Failed to get valid JSON after {MAX_JSON_RETRIES} attempts: {last_error}",
        "",
        0,
    )


def _inject_json_instruction(messages: list[dict]) -> list[dict]:
    """Inject JSON output instruction into the system message."""
    result = list(messages)
    if result and result[0].get("role") == "system":
        result[0] = {
            **result[0],
            "content": result[0]["content"] + JSON_FORCE_SUFFIX,
        }
    else:
        result.insert(0, {"role": "system", "content": JSON_FORCE_SUFFIX.strip()})
    return result


def _extract_json(text: str) -> dict:
    """Extract JSON from LLM response, handling markdown code blocks and extra text."""
    if not text or not text.strip():
        raise json.JSONDecodeError("Empty response", text, 0)
    # Try direct parse first
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try extracting from markdown code block ```json ... ```
    pattern = r"```(?:json)?\s*\n?(.*?)\n?\s*```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # Try finding first { ... } or [ ... ] block
    for start_char, end_char in [("{", "}"), ("[", "]")]:
        start = text.find(start_char)
        if start == -1:
            continue
        depth = 0
        for i in range(start, len(text)):
            if text[i] == start_char:
                depth += 1
            elif text[i] == end_char:
                depth -= 1
            if depth == 0:
                try:
                    result = json.loads(text[start : i + 1])
                    return result if isinstance(result, dict) else {"items": result}
                except json.JSONDecodeError:
                    break

    raise json.JSONDecodeError("Could not extract JSON from LLM response", text, 0)


def _camel_to_snake(name: str) -> str:
    """Convert camelCase to snake_case."""
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _snake_to_camel(name: str) -> str:
    """Convert snake_case to camelCase."""
    components = name.split("_")
    return components[0] + "".join(x.title() for x in components[1:])


def _get_field(data: dict, *keys, default=None):
    """Get field from dict with multiple key name variations (camelCase, snake_case, etc.).
    Tries each key in order, then also tries camelCase and snake_case variants.
    """
    # Try keys in order
    for key in keys:
        if key in data:
            return data[key]
    # Try camelCase and snake_case variants of all keys
    all_variants = set()
    for key in keys:
        all_variants.add(key)
        all_variants.add(_camel_to_snake(key))
        all_variants.add(_snake_to_camel(key))
    for variant in all_variants:
        if variant in data:
            return data[variant]
    return default


def _get_list_field(data: dict, *keys) -> list:
    """Get a list field from dict with multiple key name variations.
    Also handles the case where LLM returns the list directly at top level.
    """
    result = _get_field(data, *keys, default=None)
    if isinstance(result, list):
        return result
    # If data itself is a list-like dict (e.g. {"items": [...]}), check items
    if result is None:
        items = data.get("items")
        if isinstance(items, list):
            return items
    return []
