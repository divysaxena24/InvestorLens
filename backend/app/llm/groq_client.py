
"""Reusable Groq client for InvestorLens."""

from functools import lru_cache

from groq import Groq

from app.core.config import settings


@lru_cache(maxsize=1)
def get_groq_client() -> Groq:
    """Return a cached Groq client."""

    return Groq(
        api_key=settings.GROQ_API_KEY,
        timeout=settings.GROQ_TIMEOUT,
        max_retries=2,
    )


def generate_completion(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
    max_tokens: int = 2000,
) -> str:
    """Generate a response using the configured Groq model."""

    client = get_groq_client()

    completion = client.chat.completions.create(
        model=settings.GROQ_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_completion_tokens=max_tokens,
    )

    content = completion.choices[0].message.content

    if not content or not content.strip():
        raise RuntimeError("Groq returned an empty response")

    return content.strip()
