# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Provider/model metadata shared by the scheduler and read-only dashboard."""

from __future__ import annotations

import os
from collections.abc import Iterable

OPENAI = "gpt-6.3-astra"
FABLE = "claude-fable-5-2"
OPUS = "claude-opus-5-5"
GEMINI = "gemini-4-carbon"
DEEPSEEK = "deepseek-flash"

MODELS = {"openai": OPENAI, "claude": FABLE, "gemini": GEMINI, "deepseek": DEEPSEEK}
LABELS = {
    OPENAI: "GPT-6.3 Astra",
    FABLE: "Claude Fable 5.2",
    OPUS: "Claude Opus 5.5",
    GEMINI: "Gemini 4 Carbon",
    DEEPSEEK: "DeepSeek V4.1 Flash",
}
PREFIXES = {
    "OPENAI": ("gpt-", "o1", "o3", "o4"),
    "ANTHROPIC": ("claude-",),
    "GOOGLE": ("gemini-",),
    "DEEPSEEK": ("deepseek-",),
}
# Old log and control keys remain readable after the v0.2 upgrade.
LEGACY_NAMES = {
    "deepseek_v3_2": "deepseek",
    "gpt5_latest": "openai",
    "claude_sonnet_4_5": "claude",
    "gemini_pro_2_5": "gemini",
}


def provider_for(model: str) -> str:
    for provider, prefixes in PREFIXES.items():
        if model.lower().startswith(prefixes):
            return provider
    raise ValueError("Unknown model provider. Check the model ID.")


def configured_model(model: str, api_key_env: str) -> str:
    """An override can select a model, never redirect a credential to another vendor."""
    provider = provider_for(model)
    expected_keys = {f"{name}_API_KEY" for name in PREFIXES}
    if api_key_env in expected_keys and api_key_env != f"{provider}_API_KEY":
        raise ValueError("Configured model and API key provider do not match")
    override = os.getenv(f"{provider}_MODEL", "").strip()
    if override and provider_for(override) != provider:
        raise ValueError(f"{provider}_MODEL belongs to another provider")
    return override or model


def agent_key(name: str, current: Iterable[str]) -> str:
    """Prefer exact keys in custom profiles that deliberately keep legacy names."""
    alias = LEGACY_NAMES.get(name)
    return alias if alias and name not in current and alias in current else name
