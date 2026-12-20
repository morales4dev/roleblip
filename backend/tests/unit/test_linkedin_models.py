import pytest
from pydantic import ValidationError

from roleblip.linkedin.models import (
    JobDescription,
    JobMetadata,
    LinkedInJobContent,
    ParserId,
    validate_job_content,
)


def test_accepts_required_content_without_optional_fields():
    content = LinkedInJobContent(
        job_id="123", title="Developer", company="Example", about_the_job="Python"
    )

    assert validate_job_content(content) == "OK"
    record = JobDescription(source_content=content).model_dump()
    assert set(record) == {"source_content", "metadata"}
    assert record["metadata"] is None
    assert record["source_content"]["criteria"] == {}
    assert record["source_content"]["location"] is None


def test_job_metadata_is_a_sibling_of_source_content():
    content = LinkedInJobContent(
        job_id="123", title="Developer", company="Example", about_the_job="Python"
    )

    record = JobDescription(
        source_content=content,
        metadata=JobMetadata(parser=ParserId.TOP_CARD_V1),
    ).model_dump(mode="json")

    assert record["metadata"] == {"parser": "TopCardJobParserV1"}
    assert record["source_content"]["job_id"] == "123"


def test_job_description_accepts_old_record_without_metadata():
    content = {
        "job_id": "123",
        "title": "Developer",
        "company": "Example",
        "about_the_job": "Python",
    }

    record = JobDescription.model_validate({"source_content": content})

    assert record.metadata is None


@pytest.mark.parametrize("field", ["job_id", "title", "company", "about_the_job"])
@pytest.mark.parametrize("value", ["", " \t\n"])
def test_semantic_validator_rejects_missing_content(field, value):
    data = dict(job_id="123", title="Developer", company="Example", about_the_job="Python")
    data[field] = value

    assert validate_job_content(LinkedInJobContent(**data)) == "KO"


@pytest.mark.parametrize("field", ["title", "company", "about_the_job"])
def test_semantic_validator_rejects_nullable_required_text(field):
    data = dict(job_id="123", title="Developer", company="Example", about_the_job="Python")
    data[field] = None

    assert validate_job_content(LinkedInJobContent(**data)) == "KO"


def test_structural_validation_does_not_coerce_wrong_types():
    with pytest.raises(ValidationError):
        LinkedInJobContent(job_id=123, title="Developer", company="Example")
    with pytest.raises(ValidationError):
        LinkedInJobContent(job_id="123", criteria={"Employment type": 7})
