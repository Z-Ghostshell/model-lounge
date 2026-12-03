from __future__ import annotations

from model_lounge_app.serving.loaders.base import ModelLoader
from model_lounge_app.serving.loaders.lightgbm import LightGBMLoader

_LOADERS: dict[str, type[ModelLoader]] = {
    "lightgbm": LightGBMLoader,
}


def get_loader(format_name: str) -> ModelLoader:
    loader_cls = _LOADERS.get(format_name.lower())
    if loader_cls is None:
        raise ValueError(f"Unsupported model format: {format_name!r}")
    return loader_cls()
