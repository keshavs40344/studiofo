"""Core package for configuration, hardware detection, paths, errors, and logging."""

from aevora_studio.core.errors import ErrorCategory, ClassifiedError, classify_error, ProductionError

__all__ = ["ErrorCategory", "ClassifiedError", "classify_error", "ProductionError"]

