"""Load synthetic data and policy docs into hs_demo.`lakeside-customerservice`.

Run: uv run python -m data.load
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd

from data.generate import generate
from data.policy_docs import render_pdf
from data.policy_text import POLICIES, chunk_policies
from lakeside.config import Config, load_config
from lakeside.dbx import cli as _cli, sql as _sql

VOLUMES = ("raw", "policy_docs")


def cli(*args, cfg: Config):
    return _cli(*args, profile=cfg.profile, output_json=False)


def sql(statement: str, cfg: Config):
    return _sql(statement, profile=cfg.profile, warehouse_id=cfg.warehouse_id)


def volume_path(cfg: Config, volume: str) -> str:
    return f"/Volumes/{cfg.catalog}/{cfg.schema}/{volume}"


def load(cfg: Config, workdir: Path | None = None, frames: dict[str, pd.DataFrame] | None = None) -> None:
    workdir = Path(workdir or tempfile.mkdtemp())
    frames = generate() if frames is None else dict(frames)
    frames["policy_chunks"] = pd.DataFrame(chunk_policies())

    for v in VOLUMES:
        sql(f"CREATE VOLUME IF NOT EXISTS {cfg.fqn(v)}", cfg=cfg)

    for name, df in frames.items():
        local = workdir / f"{name}.parquet"
        df.to_parquet(local, index=False)
        cli("fs", "cp", str(local), f"dbfs:{volume_path(cfg, 'raw')}/{name}.parquet", "--overwrite", cfg=cfg)
        sql(
            f"CREATE OR REPLACE TABLE {cfg.fqn(name)} AS "
            f"SELECT * FROM read_files('{volume_path(cfg, 'raw')}/{name}.parquet', format => 'parquet')",
            cfg=cfg,
        )

    pdf_dir = workdir / "pdf"
    for title, text in POLICIES.items():
        pdf = render_pdf(title, text, pdf_dir)
        cli("fs", "cp", str(pdf), f"dbfs:{volume_path(cfg, 'policy_docs')}/{pdf.name}", "--overwrite", cfg=cfg)


if __name__ == "__main__":
    load(load_config())
    print("loaded")
