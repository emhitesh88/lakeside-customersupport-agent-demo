"""Ask the deployed lakeside-support agent as the Seasonal Associate (service principal persona).

    uv run python -m scripts.ask_as_seasonal "What is the email of the customer on order 10423?"

Uses the `lakeside-seasonal` Databricks CLI profile (M2M OAuth for the demo service principal), so
Unity Catalog masks, grants and Unity Gateway limits apply to the Seasonal Associate, not to you.
"""
from __future__ import annotations

import sys
import textwrap
import uuid

from lakeside.agent_client import invoke

SEASONAL_PROFILE = "lakeside-seasonal"  # written to ~/.databrickscfg by gateway.identity


def ask_as_seasonal(question: str, session: str | None = None) -> str:
    sid = session or str(uuid.uuid4())
    return invoke(question, session_id=sid, actor="seasonal-associate", profile=SEASONAL_PROFILE).text


def boxed(title: str, text: str, width: int = 88) -> str:
    inner = width - 4
    body = []
    for para in text.splitlines() or [""]:
        body += textwrap.wrap(para, inner) or [""]
    bar = "+" + "-" * (width - 2) + "+"
    rows = [f"| {title[:inner].ljust(inner)} |", bar] + [f"| {l.ljust(inner)} |" for l in body]
    return "\n".join([bar, *rows, bar])


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What is the status of order 10587?"
    print(boxed("Seasonal Associate  >  " + q, ask_as_seasonal(q)))
