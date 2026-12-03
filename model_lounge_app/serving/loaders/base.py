from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class ModelLoader(ABC):
    @abstractmethod
    def load(self, artifact_dir: str, metadata: dict[str, Any] | None) -> None:
        """Load model artifacts from a local directory."""

    @abstractmethod
    def predict(self, instances: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Run inference on pre-featurized instances."""

    @property
    @abstractmethod
    def ready(self) -> bool:
        """Whether the model is loaded and ready to serve."""
