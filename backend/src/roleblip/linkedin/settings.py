"""Validated throughput and pacing settings for LinkedIn job parsing."""

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ParserSettings(BaseModel):
    """Configure bounded LinkedIn parsing and its network pacing."""

    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    batch_size: int = Field(default=10, ge=1, le=10)
    max_jobs_per_run: int = Field(default=100, gt=0)
    url_delay_min_seconds: float = Field(default=60, ge=0)
    url_delay_max_seconds: float = Field(default=240, ge=0)
    batch_delay_min_seconds: float = Field(default=300, ge=0)
    batch_delay_max_seconds: float = Field(default=2700, ge=0)
    rate_limit_delay_min_seconds: float = Field(default=900, gt=0)
    rate_limit_delay_max_seconds: float = Field(default=1800, ge=0)

    @model_validator(mode="after")
    def validate_delay_ranges(self) -> "ParserSettings":
        ranges = (
            ("URL delay", self.url_delay_min_seconds, self.url_delay_max_seconds),
            ("Batch delay", self.batch_delay_min_seconds, self.batch_delay_max_seconds),
            (
                "Rate-limit delay",
                self.rate_limit_delay_min_seconds,
                self.rate_limit_delay_max_seconds,
            ),
        )
        for label, minimum, maximum in ranges:
            if minimum > maximum:
                raise ValueError(f"{label} minimum must not exceed its maximum.")
        return self
