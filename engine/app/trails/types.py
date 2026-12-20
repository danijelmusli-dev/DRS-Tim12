"""Shared trail types (docs/contracts/module-interfaces.md, C2 "Shared types"; api/trails.md "Values")."""

from enum import StrEnum


class Difficulty(StrEnum):
    """Trail difficulty (REQ-23)."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class TrailType(StrEnum):
    LOOP = "loop"
    ONE_WAY = "one_way"
    SUMMIT = "summit"
    RIDGE = "ridge"
    RIVERSIDE = "riverside"


class Season(StrEnum):
    SPRING = "spring"
    SUMMER = "summer"
    AUTUMN = "autumn"
    WINTER = "winter"
    ALL_YEAR = "all_year"


class StartTimeOfDay(StrEnum):
    EARLY_MORNING = "early_morning"
    MORNING = "morning"
    MIDDAY = "midday"
    AFTERNOON = "afternoon"


class TagCode(StrEnum):
    """Extra tags of a trail (REQ-23)."""

    MARKED = "marked"
    WATER_SOURCE = "water_source"
    MOUNTAIN_HUT = "mountain_hut"
    CHILD_FRIENDLY = "child_friendly"
    PETS_ALLOWED = "pets_allowed"
