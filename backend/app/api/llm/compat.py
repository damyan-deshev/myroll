from __future__ import annotations

import sys
from typing import TypeVar

T = TypeVar("T")


def compat_attr(name: str, default: T) -> T:
    module = sys.modules.get("backend.app.api.routes_llm")
    if module is None:
        return default
    return getattr(module, name, default)


__all__ = ["compat_attr"]
