"""Unity Gateway inference client (OpenAI SDK against the unified mlflow/v1 API)."""
from __future__ import annotations

from databricks.sdk.core import Config as SdkConfig
from openai import OpenAI

from lakeside.config import Config


def base_url(cfg: Config) -> str:
    return f"{cfg.host.rstrip('/')}/ai-gateway/mlflow/v1"


def token(profile: str) -> str:
    """Bearer token for any profile type (U2M OAuth, M2M service principal, PAT)."""
    return SdkConfig(profile=profile).authenticate()["Authorization"].split(" ", 1)[1]


def client(cfg: Config, profile: str | None = None) -> OpenAI:
    return OpenAI(api_key=token(profile or cfg.profile), base_url=base_url(cfg), max_retries=0)
