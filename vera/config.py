"""Configuration management for Vera Intelligence."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "openai").strip().lower())
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", "").strip())
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "").strip())
    llm_base_url: str = field(default_factory=lambda: os.getenv("LLM_BASE_URL", "").strip())
    llm_timeout_seconds: float = field(default_factory=lambda: float(os.getenv("LLM_TIMEOUT_SECONDS", "12")))
    llm_max_retries: int = field(default_factory=lambda: int(os.getenv("LLM_MAX_RETRIES", "1")))

    team_name: str = field(default_factory=lambda: os.getenv("TEAM_NAME", "Vera Intelligence"))
    team_members: list[str] = field(
        default_factory=lambda: [m.strip() for m in os.getenv("TEAM_MEMBERS", "Ishkraj Ansari").split(",") if m.strip()]
    )
    contact_email: str = field(default_factory=lambda: os.getenv("CONTACT_EMAIL", "ishkraj.ansari.ug23@nsut.ac.in"))
    bot_version: str = field(default_factory=lambda: os.getenv("BOT_VERSION", "1.0.0"))

    dataset_dir: Path = field(default_factory=lambda: BASE_DIR / os.getenv("DATASET_DIR", "dataset/expanded"))
    seed_dataset_dir: Path = field(default_factory=lambda: BASE_DIR / "dataset")
    max_context_payload_bytes: int = 500 * 1024  # 500 KB official cap
    max_actions_per_tick: int = 20               # 20 actions/tick official cap
    request_deadline_seconds: float = 25.0       # Comfortably under 30s official limit


def get_settings() -> Settings:
    return Settings()
