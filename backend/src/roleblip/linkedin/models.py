"""Typed LinkedIn source content and its explicit acceptance policy."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ParserId(StrEnum):
    """Identify a versioned LinkedIn job-content parser implementation."""

    EXPANDABLE_DESCRIPTION_V1 = "ExpandableDescriptionJobParserV1"
    TOP_CARD_V1 = "TopCardJobParserV1"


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


class JobMetadata(BaseModel):
    """Contain metadata created by RoleBlip rather than extracted from LinkedIn."""

    model_config = ConfigDict(strict=True, extra="allow")

    parser: ParserId = Field(strict=False)


class JobDescription(BaseModel):
    """Contain source content while preserving any previously stored extra fields."""

    model_config = ConfigDict(strict=True, extra="allow")

    source_content: LinkedInJobContent
    metadata: JobMetadata | None = None


def validate_job_content(content: LinkedInJobContent) -> Literal["OK", "KO"]:
    """Return OK only when the four semantically required fields have content."""
    required = (content.job_id, content.title, content.company, content.about_the_job)
    return "OK" if all(value is not None and value.strip() for value in required) else "KO"
