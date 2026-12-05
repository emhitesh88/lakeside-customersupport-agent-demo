"""Unity Gateway service policies on the agent's model service `lakeside_support_claude`.

Service policies live in the model service's `config.service_policies` (the shape the Unity Gateway
UI writes; captured from the UI and read back with `get-model-service --debug`). The whole list is
replaced on every apply, so this file is the source of truth.

- lakeside_card_deny        Deny requests that contain a credit card number (input)
- lakeside_block_jailbreak  Built-in jailbreak / prompt-injection guardrail (input)
- lakeside_pii_mask         Mask email addresses and phone numbers (input and output)

Policies apply to all account users (principals aren't configurable yet in the Beta).

Run: uv run python -m gateway.policies
"""
from __future__ import annotations

from gateway.model_service import SERVICE_ID
from lakeside.config import Config, load_config
from lakeside.dbx import cli as _cli

DENY_ACTION = "block"
MASK_ACTION = "transform"
# LLM-judge built-ins (jailbreak) need an evaluator model service; Haiku is fast and cheap.
EVALUATOR = "system.ai.claude-haiku-5-5"


def cli(*args, cfg: Config, json_body=None):
    return _cli(*args, json_body=json_body, profile=cfg.profile)


def _builtin(name: str, handler: str, rank: int, **options: str) -> dict:
    return {"name": name, "handler": handler, "policy_type": "POLICY_TYPE_BUILTIN", "rank": rank,
            "options": {"dry_run": "false", **options}}


def service_policies() -> list[dict]:
    return [
        _builtin("lakeside_card_deny", "system.ai.detect_sensitive_data", 1,
                 action=DENY_ACTION, categories="class.credit_card", phases="pre_call"),
        _builtin("lakeside_block_jailbreak", "system.ai.block_jailbreak", 2, phases="pre_call",
                 model_service=EVALUATOR),
        _builtin("lakeside_pii_mask", "system.ai.detect_sensitive_data", 3,
                 action=MASK_ACTION, categories="class.email_address,class.phone_number",
                 phases="pre_call,post_call"),
    ]


def apply(cfg: Config) -> None:
    path = (f"/api/2.1/unity-catalog/model-services/{cfg.uc_name(SERVICE_ID)}"
            "?update_mask=config.service_policies")
    cli("api", "patch", path, cfg=cfg, json_body={"config": {"service_policies": service_policies()}})


if __name__ == "__main__":
    apply(load_config())
    print("service policies applied")
