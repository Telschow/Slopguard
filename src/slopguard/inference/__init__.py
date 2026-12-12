from typing import TYPE_CHECKING

from ..config import Settings
from .base import InferenceProvider, InferenceResult, LLMAssessment, NullProvider

if TYPE_CHECKING:
    pass
from .mistral import MistralProvider

__all__ = ["InferenceProvider", "InferenceResult", "LLMAssessment", "NullProvider", "MistralProvider"]


def make_provider(settings: Settings) -> InferenceProvider:
    """Build the configured provider. Default 'none' keeps the system offline/deterministic."""
    if settings.inference_provider == "mistral":
        return MistralProvider(model=settings.inference_model)
    return NullProvider()
