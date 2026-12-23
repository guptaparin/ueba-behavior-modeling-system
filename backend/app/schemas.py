"""Request bodies. Unknown fields and out-of-range values are rejected."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.cities import CITIES
from app.scenarios import PRESETS, RANGES


def _within(name: str):
    low, high = RANGES[name]
    return Field(None, ge=low, le=high)


class Tuning(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hour: float | None = _within("hour")
    duration_hours: float | None = _within("duration_hours")
    failed_attempts: int | None = _within("failed_attempts")
    files_accessed: int | None = _within("files_accessed")
    data_mb: float | None = _within("data_mb")
    sensitive_files: int | None = _within("sensitive_files")
    travel_gap_hours: float | None = _within("travel_gap_hours")
    location: str | None = None
    device: Literal["usual", "new"] | None = None
    device_name: str | None = Field(None, min_length=1, max_length=40)
    ip: Literal["usual", "new"] | None = None

    @field_validator("location")
    @classmethod
    def known_city(cls, value):
        if value is not None and value not in CITIES:
            raise ValueError("unknown city")
        return value

    def overrides(self) -> dict:
        """What the caller set. Only the travel gap may be cleared with null."""
        sent = self.model_dump(exclude_unset=True)
        return {k: v for k, v in sent.items() if v is not None or k == "travel_gap_hours"}


class SimulatorRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    preset: Literal[tuple(PRESETS)]
    params: Tuning = Tuning()
    save: bool = False


class Triage(BaseModel):
    action: Literal["escalate", "mark_safe", "lock_user", "reopen"]
