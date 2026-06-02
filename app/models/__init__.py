"""Model package initialization"""
from app.models.shared import (
    User, Room, Preference, IoTData, Violation,
    CovenanPlan, GovernanceRevision, Vote, VoteRecord,
    UserHabit, TimestampMixin
)
from app.models.school import School

__all__ = [
    "User",
    "Room",
    "Preference",
    "IoTData",
    "Violation",
    "CovenanPlan",
    "GovernanceRevision",
    "Vote",
    "VoteRecord",
    "UserHabit",
    "TimestampMixin",
    "School",
]
