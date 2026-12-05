"""Unity Gateway model service `lakeside_support_claude`: Databricks-hosted Claude Haiku 5.5 with
Sonnet 5.5 fallback, per-group rate limits and an inference table.

Run: uv run python -m gateway.model_service
"""
from __future__ import annotations

from lakeside.config import Config, load_config
from lakeside.dbx import CliError, cli as _cli

SERVICE_ID = "lakeside_support_claude"
PRIMARY_MODEL = "models/system.ai.databricks-claude-haiku-5-5"
FALLBACK_MODEL = "models/system.ai.databricks-claude-sonnet-5-5"


def cli(*args, cfg: Config, json_body=None):
    return _cli(*args, json_body=json_body, profile=cfg.profile)


def resource_name(cfg: Config, service_id: str = SERVICE_ID) -> str:
    return f"model-services/{cfg.uc_name(service_id)}"


def _ppt(name: str, model: str) -> dict:
    return {"name": name, "destination_type": "DESTINATION_TYPE_PAY_PER_TOKEN_FOUNDATION_MODEL",
            "pay_per_token_config": {"model": model}}


def build_payload(cfg: Config, seasonal_rpm: int = 3, default_rpm: int = 30, primary_model: str = PRIMARY_MODEL) -> dict:
    return {
        "comment": "Lakeside support agent LLM: governed by Unity Gateway (demo)",
        "config": {
            "routing": {
                "destinations": [_ppt("primary", primary_model)],
                "fallback": {"destinations": [_ppt("fallback", FALLBACK_MODEL)]},
            },
            "rate_limits": [
                {"key": "RATE_LIMIT_KEY_USER_DEFAULT", "renewal_period": "RATE_LIMIT_RENEWAL_PERIOD_MINUTE", "requests": default_rpm},
                {"key": "RATE_LIMIT_KEY_USER_GROUP", "principal": cfg.seasonal_group,
                 "renewal_period": "RATE_LIMIT_RENEWAL_PERIOD_MINUTE", "requests": seasonal_rpm},
            ],
            "inference_table": {"parent": cfg.schema_resource, "table_name_prefix": SERVICE_ID},
        },
    }


def grant_execute(cfg: Config, securable_type: str, obj: str, principals: list[str]) -> None:
    cli("grants", "update", securable_type, cfg.uc_name(obj), cfg=cfg,
        json_body={"changes": [{"principal": p, "add": ["EXECUTE"]} for p in principals]})


def ensure_model_service(cfg: Config, grant: bool = True, **payload_kw) -> dict:
    payload = build_payload(cfg, **payload_kw)
    try:
        cli("ai-gateway", "get-model-service", resource_name(cfg), cfg=cfg)
        result = cli("ai-gateway", "update-model-service", resource_name(cfg), "config.rate_limits",
                     cfg=cfg, json_body={"config": {"rate_limits": payload["config"]["rate_limits"]}})
    except CliError as e:
        if not e.not_found:
            raise
        result = cli("ai-gateway", "create-model-service", cfg.schema_resource, SERVICE_ID, cfg=cfg, json_body=payload)
    if grant:
        grant_execute(cfg, "model_service", SERVICE_ID, [cfg.care_group, cfg.seasonal_group])
    return result


if __name__ == "__main__":
    print(ensure_model_service(load_config())["name"])
