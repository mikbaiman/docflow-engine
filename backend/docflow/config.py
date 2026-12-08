"""12-factor configuration: every setting can be overridden via ``DOCFLOW_*`` env vars."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DOCFLOW_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "docflow-engine"
    environment: Literal["development", "production", "test"] = "development"
    log_level: str = "INFO"

    storage_dir: Path = Field(default=BACKEND_ROOT / ".data", description="Artifacts & state.")
    plugin_dirs: Annotated[list[Path], NoDecode] = Field(
        default_factory=lambda: [BACKEND_ROOT / "plugins"],
        description="Comma-separated list of directories scanned for plugins.",
    )
    examples_dir: Path = Field(
        default=BACKEND_ROOT.parent / "examples",
        description="Folder with workflows/*.json and generate_samples.py.",
    )
    samples_dir: Path | None = Field(
        default=None,
        description="Where sample images live (default: <examples_dir>/sample_images).",
    )
    seed_examples: bool = Field(
        default=True, description="Generate the synthetic sample images on start-up if missing."
    )
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    max_upload_mb: int = Field(default=50, ge=1)
    max_workers: int = Field(default=2, ge=1)

    @field_validator("plugin_dirs", "cors_origins", mode="before")
    @classmethod
    def _parse_csv(cls, value: object) -> object:
        # NoDecode fields arrive as raw strings from the environment: "a,b,c"
        if isinstance(value, str):
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    @property
    def resolved_samples_dir(self) -> Path:
        return self.samples_dir or self.examples_dir / "sample_images"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
