"""RunContext: execution-scoped configuration passed to every step."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class RunContext:
    run_id: str
    experiment_id: str
    experiment_name: str
    step_id: str | None = None
    params: dict[str, Any] = field(default_factory=dict)
    training_env: str | None = None
    load_env: str | None = None

    _TEMPLATE_RE = re.compile(r"\{\{\s*ctx\.(\w+)\s*\}\}")

    def resolve_template(self, value: Any) -> Any:
        if isinstance(value, str):

            def _replacer(match: re.Match) -> str:
                key = match.group(1)
                if key not in self.params:
                    return ""
                resolved = self.params[key]
                if resolved is None:
                    return ""
                return str(resolved)

            return self._TEMPLATE_RE.sub(_replacer, value)
        if isinstance(value, dict):
            return {k: self.resolve_template(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.resolve_template(v) for v in value]
        return value

    def resolve_params(self, params: dict[str, Any]) -> dict[str, Any]:
        return self.resolve_template(params)
