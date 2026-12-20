"""Shared trail types (docs/contracts/module-interfaces.md, C2 "Shared types")."""

from enum import StrEnum


class Difficulty(StrEnum):
    """Trail difficulty (REQ-23)."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
