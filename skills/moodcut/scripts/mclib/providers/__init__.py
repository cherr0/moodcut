"""연결 고르기."""
from __future__ import annotations

from .gemini_credit import GeminiProvider
from .mock import MockProvider
from .openai_credit import OpenAIProvider
from .subscription import SubscriptionProvider

REGISTRY = {"mock": MockProvider, "subscription": SubscriptionProvider,
            "openai": OpenAIProvider, "gemini": GeminiProvider}


def get_provider(name: str, cfg: dict, workdir=None):
    if name not in REGISTRY:
        raise KeyError(name)
    return REGISTRY[name](cfg, workdir)
