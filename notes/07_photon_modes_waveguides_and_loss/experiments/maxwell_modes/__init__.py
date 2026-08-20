"""Stable cross-section eigenmode workflow built on the Notes7 FEMWELL stack."""

from .schema import ModeCase, ModeCaseValidationError, load_case, validate_case

__all__ = ["ModeCase", "ModeCaseValidationError", "load_case", "validate_case"]
