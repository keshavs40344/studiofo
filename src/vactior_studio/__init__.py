"""Public Vactior Studio Python package facade."""
from __future__ import annotations

import aevora_studio as _engine

__version__ = _engine.__version__
__path__ = _engine.__path__
__all__ = getattr(_engine, "__all__", [])
