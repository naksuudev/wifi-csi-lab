from typing import Literal
import math
from pydantic import BaseModel, Field, model_validator

Label = Literal["Unlabeled", "Empty Room", "Walking", "Other Movement"]


class Packet(BaseModel):
    version: Literal[1] = 1
    source: Literal["simulation", "hardware"]
    seq: int = Field(ge=0)
    timestamp: float = Field(ge=0, allow_inf_nan=False)
    rssi: float = Field(ge=-120, le=0, allow_inf_nan=False)
    amplitude: list[float] = Field(min_length=8, max_length=128)
    phase: list[float] | None = None
    channel: int | None = Field(default=None, ge=1, le=14)
    subcarriers: list[int]
    layout: str = "illustrative-51"

    @model_validator(mode="after")
    def valid(self):
        if len(self.amplitude) != len(self.subcarriers) or len(
            set(self.subcarriers)
        ) != len(self.subcarriers):
            raise ValueError("Invalid subcarrier mapping")
        if not all(math.isfinite(x) and 0 <= x <= 10000 for x in self.amplitude):
            raise ValueError("Invalid amplitude")
        if self.phase is not None and (
            len(self.phase) != len(self.amplitude)
            or not all(math.isfinite(x) for x in self.phase)
        ):
            raise ValueError("Invalid phase")
        return self


class Settings(BaseModel):
    seed: int = Field(default=42, ge=0, le=2**32 - 1)
    scenario: Literal["empty", "walking", "manual"] = "empty"
    person: tuple[float, float] = (0.5, 0.5)
    router: tuple[float, float] = (0.12, 0.3)
    receiver: tuple[float, float] = (0.88, 0.7)
    threshold: float = Field(default=4, ge=2, le=15)
    calibration_seconds: float = Field(default=5, ge=3, le=30)

    @model_validator(mode="after")
    def positions(self):
        for point in [self.person, self.router, self.receiver]:
            if not all(math.isfinite(x) and 0 <= x <= 1 for x in point):
                raise ValueError("Positions must be in [0,1]")
        return self
