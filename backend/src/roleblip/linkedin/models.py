"""Typed LinkedIn source content and its explicit acceptance policy."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LinkedInJobContent(BaseModel):
    """Represent the source fields extracted directly from a LinkedIn job page."""

    model_config = ConfigDict(strict=True, extra="allow")

    job_id: str
    title: str | None = None
    company: str | None = None
    location: str | None = None
    posted_time: str | None = None
    applicants: str | None = None
    criteria: dict[str, str] = Field(default_factory=dict)
    about_the_job: str | None = None


class JobDescription(BaseModel):
    """Contain source content while preserving any previously stored extra fields."""

    model_config = ConfigDict(strict=True, extra="allow")

    source_content: LinkedInJobContent


def validate_job_content(content: LinkedInJobContent) -> Literal["OK", "KO"]:
    """Return OK only when the four semantically required fields have content."""
    required = (content.job_id, content.title, content.company, content.about_the_job)
    return "OK" if all(value is not None and value.strip() for value in required) else "KO"
