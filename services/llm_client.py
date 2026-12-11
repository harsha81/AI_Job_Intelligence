import json
import os

from dotenv import load_dotenv
import requests

load_dotenv()

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
FALLBACK_GROQ_MODELS = [
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
    "llama-3.3-70b-versatile",
]


def is_groq_configured() -> bool:
    """Return True if a non-placeholder GROQ_API_KEY is available in environment."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    return bool(api_key and api_key != "your_groq_api_key")


def call_groq_chat(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.3,
    max_tokens: int = 1200,
) -> str | None:
    """Call Groq's chat API, trying GROQ_MODEL first and falling back across available models."""
    if not is_groq_configured():
        return None

    api_key = os.getenv("GROQ_API_KEY", "").strip()
    configured_model = os.getenv("GROQ_MODEL", "").strip()
    candidate_models = (
        [configured_model, *[m for m in FALLBACK_GROQ_MODELS if m != configured_model]]
        if configured_model
        else FALLBACK_GROQ_MODELS
    )

    for model in candidate_models:
        try:
            response = requests.post(
                GROQ_API_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                timeout=25,
            )
            if response.status_code == 404:
                continue
            response.raise_for_status()
            content = response.json()["choices"][0]["message"].get("content")
            if content:
                return content.strip()
        except Exception:
            continue

    return None


def call_groq_json(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.3,
    max_tokens: int = 1200,
):
    """Call Groq and parse the JSON response (stripping optional markdown code fences)."""
    raw = call_groq_chat(system_prompt, user_prompt, temperature=temperature, max_tokens=max_tokens)
    if not raw:
        return None

    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    try:
        return json.loads(cleaned)
    except Exception:
        return None
