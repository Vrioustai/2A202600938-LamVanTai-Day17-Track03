from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from model_provider import ProviderConfig


@dataclass
class LabConfig:
    """Shared configuration for the lab."""

    base_dir: Path
    data_dir: Path
    state_dir: Path
    compact_threshold_tokens: int
    compact_keep_messages: int
    model: ProviderConfig
    judge_model: ProviderConfig


def load_config(base_dir: Path | None = None) -> LabConfig:
    """Load environment variables and return a LabConfig."""
    root = (base_dir or Path(__file__).resolve().parent.parent).resolve()
    
    # Load from .env if present
    load_dotenv(root / ".env")

    # Create state directory
    state_dir = root / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    
    # Default parameters for offline/testing mode.
    # In a real app, threshold might be 4000+, here we use 200 so it triggers often for tests.
    compact_threshold_tokens = int(os.environ.get("COMPACT_THRESHOLD_TOKENS", "200"))
    compact_keep_messages = int(os.environ.get("COMPACT_KEEP_MESSAGES", "2"))

    # Provider settings
    provider_name = os.environ.get("LLM_PROVIDER", "custom")
    model_name = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    api_key = os.environ.get(f"{provider_name.upper()}_API_KEY", "dummy-key")
    base_url = os.environ.get(f"{provider_name.upper()}_BASE_URL", None)
    
    model_config = ProviderConfig(
        provider=provider_name,
        model_name=model_name,
        temperature=0.7,
        api_key=api_key,
        base_url=base_url
    )
    
    # Judge model (optional, used if we want to run auto-evals with LLMs)
    judge_config = ProviderConfig(
        provider=provider_name,
        model_name=model_name,
        temperature=0.0,
        api_key=api_key,
        base_url=base_url
    )

    return LabConfig(
        base_dir=root,
        data_dir=root / "data",
        state_dir=state_dir,
        compact_threshold_tokens=compact_threshold_tokens,
        compact_keep_messages=compact_keep_messages,
        model=model_config,
        judge_model=judge_config
    )
