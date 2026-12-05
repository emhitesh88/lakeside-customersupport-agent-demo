"""Demo configuration. Real values live in git-ignored config.local.toml."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

import tomli_w

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config.local.toml"


@dataclass(frozen=True)
class Config:
    host: str
    profile: str
    catalog: str
    schema: str
    warehouse_id: str
    user_email: str
    sp_name: str
    care_group: str
    seasonal_group: str
    sp_app_id: str | None = None
    genie_space_id: str | None = None
    seasonal_profile: str = "lakeside-seasonal"

    def fqn(self, obj: str) -> str:
        """SQL name, schema back-quoted (it contains a hyphen)."""
        return f"{self.catalog}.`{self.schema}`.{obj}"

    def uc_name(self, obj: str) -> str:
        """Unquoted three-part name used by UC/Gateway APIs."""
        return f"{self.catalog}.{self.schema}.{obj}"

    @property
    def schema_resource(self) -> str:
        return f"schemas/{self.catalog}.{self.schema}"


def load_config(path: str | Path = DEFAULT_PATH) -> Config:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: copy config.example.toml to config.local.toml and fill it in")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    known = {f.name for f in fields(Config)}
    return Config(**{k: v for k, v in data.items() if k in known})


def save_value(key: str, value: str, path: str | Path = DEFAULT_PATH) -> None:
    """Persist a discovered ID (SP app id, Genie space id) into the local config."""
    path = Path(path)
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    data[key] = value
    path.write_text(tomli_w.dumps(data), encoding="utf-8")
