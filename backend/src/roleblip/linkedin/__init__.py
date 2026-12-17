"""Script-callable LinkedIn job parsing and typed source content."""

from roleblip.linkedin.batch_processor import ParseInputError, ParseResult, parse_jobs
from roleblip.linkedin.models import JobDescription, LinkedInJobContent, validate_job_content

__all__ = [
    "JobDescription",
    "LinkedInJobContent",
    "ParseInputError",
    "ParseResult",
    "parse_jobs",
    "validate_job_content",
]
