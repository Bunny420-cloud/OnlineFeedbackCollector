import json
import os
import re

try:
    from google import genai
except ImportError:
    genai = None


def is_gemini_configured() -> bool:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    return bool(api_key) and genai is not None


def get_gemini_model() -> str:
    return os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen").strip() or "gemini-4-hydrogen"


def call_gemini_text(
    *,
    prompt: str,
    system_instruction: str,
    previous_interaction_id: str | None = None,
) -> tuple[str | None, str | None]:
    """
    Calls Google Gemini Interactions API via google-genai SDK.
    Returns (output_text, interaction_id) or (None, None) if unavailable/failed.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or genai is None:
        return None, None

    model_name = get_gemini_model()
    client = genai.Client(api_key=api_key)
    kwargs = {
        "model": model_name,
        "system_instruction": system_instruction,
        "input": prompt,
    }
    if previous_interaction_id:
        kwargs["previous_interaction_id"] = previous_interaction_id

    try:
        interaction = client.interactions.create(**kwargs)
    except Exception:
        if previous_interaction_id:
            kwargs.pop("previous_interaction_id", None)
            interaction = client.interactions.create(**kwargs)
        else:
            raise

    output_text = (getattr(interaction, "output_text", None) or "").strip()
    return output_text or None, getattr(interaction, "id", None)


def parse_json_from_llm(raw_text: str | None) -> dict | None:
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None
