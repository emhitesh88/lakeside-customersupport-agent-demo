"""Quality for lakeside-support: `policy_adherence` judge, offline eval set, production monitoring.

    uv run python -m quality.judge register   # register + start the judge on the agent's traces
    uv run python -m quality.judge eval       # run the 10-question eval against the deployed agent
"""
from __future__ import annotations

import json
import os
import sys
import tomllib
import uuid
from pathlib import Path

from lakeside.config import Config, load_config

ROOT = Path(__file__).resolve().parent.parent
EVAL_SET = Path(__file__).resolve().parent / "eval_set.jsonl"
AGENT_TOML = ROOT / "agents" / "lakeside-support" / "agent.toml"
AGENT_TEMPLATE = AGENT_TOML.with_name("agent.toml.template")

JUDGE_NAME = "policy_adherence"
GUIDELINE = (
    "Apply the remedy rules only when the question is about a damaged or late order or asks what to "
    "offer: then the remedy must match the Lakeside refund_policy rules (damaged on arrival: free "
    "replacement or 100% store credit, refund only if the customer asks; Premium members: extra 10% "
    "goodwill store credit; more than 5 days late: 15% of order value as store credit; any single "
    "store credit above $150 needs Customer Care Lead approval). For every question, the policy facts "
    "stated must be correct, no rules or amounts may be invented, and the response must cite at least "
    "one Lakeside policy document by name (Returns & Refunds, Shipping & Delays, Warranty, Premium "
    "Membership, Store Credit Terms) or the refund_policy skill. Asking for an order number to look up "
    "facts, or adding extra correct context, is acceptable and is not a reason to fail."
)


def load_eval_set() -> list[dict]:
    return [json.loads(l) for l in EVAL_SET.read_text(encoding="utf-8").splitlines() if l.strip()]


def experiment_name() -> str:
    # agent.toml is rendered (git-ignored); the template carries the same [tracing] section.
    path = AGENT_TOML if AGENT_TOML.exists() else AGENT_TEMPLATE
    with path.open("rb") as f:
        return tomllib.load(f)["tracing"]["experiment_name"]


def pass_rate(values: list) -> float:
    if not values:
        return 0.0
    return sum(1 for v in values if str(v).lower() in ("yes", "true", "pass")) / len(values)


def span_summary(spans) -> dict:
    tools = [s.name for s in spans if str(s.span_type) == "TOOL"]
    models = []
    for s in spans:
        if str(s.span_type) == "CHAT_MODEL" and isinstance(s.inputs, dict) and s.inputs.get("model"):
            models.append(s.inputs["model"])
    return {"tools": tools, "models": models}


def _mlflow(cfg: Config):
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    os.environ["DATABRICKS_CONFIG_PROFILE"] = cfg.profile
    import mlflow

    mlflow.set_tracking_uri("databricks")
    mlflow.set_experiment(experiment_name())
    return mlflow


def _judge():
    from mlflow.genai.scorers import Guidelines

    return Guidelines(name=JUDGE_NAME, guidelines=GUIDELINE)


def register_judge(cfg: Config, sample_rate: float = 1.0):
    """Register `policy_adherence` on the agent's trace experiment and start production monitoring."""
    mlflow = _mlflow(cfg)
    from mlflow.genai.scorers import ScorerSamplingConfig, delete_scorer, list_scorers
    from mlflow.tracing import set_databricks_monitoring_sql_warehouse_id

    exp = mlflow.get_experiment_by_name(experiment_name())
    set_databricks_monitoring_sql_warehouse_id(sql_warehouse_id=cfg.warehouse_id, experiment_id=exp.experiment_id)
    if any(s.name == JUDGE_NAME for s in list_scorers()):
        delete_scorer(name=JUDGE_NAME)
    judge = _judge().register(name=JUDGE_NAME)
    return judge.start(sampling_config=ScorerSamplingConfig(sample_rate=sample_rate))


def predict(query: str) -> str:
    from lakeside.agent_client import invoke

    sid = str(uuid.uuid4())
    return invoke(query, session_id=sid, actor=f"eval-{sid}").text


def run_eval(cfg: Config) -> dict:
    mlflow = _mlflow(cfg)
    from mlflow.genai.scorers import Correctness

    result = mlflow.genai.evaluate(data=load_eval_set(), predict_fn=predict, scorers=[_judge(), Correctness()])
    df = result.result_df
    col = next(c for c in df.columns if c.startswith(JUDGE_NAME) and c.endswith("value"))
    return {"run_id": result.run_id, "pass_rate": pass_rate(list(df[col])), "n": len(df)}


if __name__ == "__main__":
    cfg = load_config()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "eval"
    if cmd == "register":
        print(register_judge(cfg))
    else:
        print(run_eval(cfg))
