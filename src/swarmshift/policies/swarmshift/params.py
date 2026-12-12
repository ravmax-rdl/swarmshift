"""Swarmshift's parameters. The defaults are untuned, except k* and T_hold, set by hand on
training seeds (spec §5.5); Optuna tunes them all (§5.7)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SwarmshiftParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    a: float = Field(1.0, ge=0)  # stimulus per waiting task
    b: float = Field(0.5, ge=0)  # stimulus per minute of the oldest task's age
    c: float = Field(1.0, ge=0)  # deadline urgency weight
    d: float = Field(0.2, ge=0)  # stimulus per forecast arrival; nothing with the forecaster off
    theta_primary: float = 5.0  # starting threshold for the classes of the person's role
    theta_other: float = 15.0  # starting threshold for their other licensed classes
    theta_min: float = Field(1.0, gt=0)
    theta_max: float = 30.0
    xi: float = Field(1.0, ge=0)  # threshold drop after doing a task of a class
    phi: float = Field(0.5, ge=0)  # threshold rise for the classes they didn't do
    travel_weight: float = Field(0.0, ge=0)  # lambda: seconds of age one second of travel costs
    k_star: int = Field(2, ge=1)  # soft cap on pickers checked in to an aisle
    t_hold_s: float = Field(0.0, ge=0)  # longest hold at a closed gate
    t_backout_s: float = Field(90.0, ge=0)  # blocked this long in an aisle, back out
    heavy_cap: int = Field(3, ge=1)  # heavy tasks in a row before light work comes first
    reserve_size: int = Field(2, ge=0)  # R: counters kept counting while the floor is calm
    reserve_release: float = Field(40.0, gt=0)  # Ŝ: total stimulus that releases them
    overflow_congestion_s: float = Field(
        30.0, ge=0
    )  # cost of each person, truck or list in an aisle

    @model_validator(mode="after")
    def _thresholds_within_bounds(self) -> SwarmshiftParams:
        if self.theta_min > self.theta_max:
            raise ValueError("theta_min must not exceed theta_max")
        for name in ("theta_primary", "theta_other"):
            if not self.theta_min <= getattr(self, name) <= self.theta_max:
                raise ValueError(f"{name} must be within [theta_min, theta_max]")
        return self
