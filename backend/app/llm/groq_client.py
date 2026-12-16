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
    max_tokens: int = 6000,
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
        reasoning_effort="low",
    )

    choice = completion.choices[0]
    message = choice.message

    print("GROQ DIAGNOSTICS:")
    print("Finish reason:", choice.finish_reason)
    print(
        "Completion tokens:",
        completion.usage.completion_tokens if completion.usage else None,
    )
    print(
        "Reasoning length:",
        len(getattr(message, "reasoning", "") or ""),
    )
    print("Content present:", bool(message.content))
    print("Refusal present:", bool(getattr(message, "refusal", None)))

    content = message.content

    if not content or not content.strip():
        raise RuntimeError("Groq returned an empty response")

    return content.strip()
