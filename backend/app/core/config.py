from urllib.parse import quote, urlsplit, urlunsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    CLERK_ISSUER: str

    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_COLLECTION: str = "investorlens_chunks"

    UPSTASH_REDIS_URL: str = ""
    UPSTASH_REDIS_TOKEN: str = ""
    REDIS_URL: str = ""

    GROQ_API_KEY: str
    GROQ_MODEL: str = "openai/gpt-oss-20b"
    GROQ_TIMEOUT: float = 45.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def effective_redis_url(self) -> str:
        """Resolve the async Redis TLS URL from Upstash or fallback settings."""
        raw_url = self.UPSTASH_REDIS_URL.strip()
        token = self.UPSTASH_REDIS_TOKEN.strip()

        if raw_url:
            parsed = urlsplit(raw_url)
            if parsed.scheme in ("http", "https"):
                if not parsed.hostname:
                    raise ValueError("Invalid UPSTASH_REDIS_URL hostname")
                if not token:
                    raise ValueError(
                        "UPSTASH_REDIS_TOKEN is required when using an HTTPS Upstash URL"
                    )
                encoded_token = quote(token, safe="")
                return f"rediss://default:{encoded_token}@{parsed.hostname}:6379"

            if parsed.scheme in ("redis", "rediss"):
                if not parsed.password and token and parsed.hostname:
                    username = parsed.username or "default"
                    encoded_token = quote(token, safe="")
                    port_part = f":{parsed.port}" if parsed.port else ""
                    netloc = f"{username}:{encoded_token}@{parsed.hostname}{port_part}"
                    return urlunsplit(
                        (parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment)
                    )
                return raw_url

            return raw_url

        if self.REDIS_URL.strip():
            return self.REDIS_URL.strip()

        return "redis://localhost:6379/0"


settings = Settings()
