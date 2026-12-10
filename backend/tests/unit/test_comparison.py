import asyncio
import json
from types import SimpleNamespace

import pytest

import roleblip.comparison as comparison


CV_TEXT = "Built Python services and orchestrated data pipelines with Airflow."
JD_TEXT = "Required: Python and Kubernetes. Preferred: Airflow."


def _response(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=content),
            )
        ]
    )


def _valid_response() -> str:
    return json.dumps(
        {
            "criteria": [
                {
                    "category": "required",
                    "criterion": "Python development",
                    "status": "match",
                    "evidence": "Built Python services",
                },
                {
                    "category": "required",
                    "criterion": "Kubernetes",
                    "status": "not_evidenced",
                    "evidence": "",
                },
                {
                    "category": "preferred",
                    "criterion": "Airflow",
                    "status": "partial_match",
                    "evidence": "data pipelines with Airflow.",
                },
            ]
        }
    )


def test_compare_texts_renders_evidence_with_one_provider_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MODEL_NAME", "test-provider/test-model")
    requests: list[dict[str, object]] = []

    async def fake_acompletion(**kwargs: object) -> SimpleNamespace:
        requests.append(kwargs)
        return _response(_valid_response())

    monkeypatch.setattr(comparison.litellm, "acompletion", fake_acompletion)

    report = asyncio.run(comparison.compare_texts(CV_TEXT, JD_TEXT))

    assert len(requests) == 1
    assert requests[0]["model"] == "test-provider/test-model"
    assert requests[0]["num_retries"] == 0
    assert "Built Python services" in report
    assert "data pipelines with Airflow." in report
    assert "Required" in report
    assert "Preferred" in report
    assert "Match" in report
    assert "Partial match" in report
    assert "Not evidenced" in report
    assert "score" not in report.lower()


def test_compare_texts_rejects_cv_evidence_not_present_in_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MODEL_NAME", "test-provider/test-model")
    requests: list[dict[str, object]] = []
    invalid_response = json.dumps(
        {
            "criteria": [
                {
                    "category": "required",
                    "criterion": "Kubernetes",
                    "status": "match",
                    "evidence": "Led a Kubernetes migration",
                }
            ]
        }
    )

    async def fake_acompletion(**kwargs: object) -> SimpleNamespace:
        requests.append(kwargs)
        return _response(invalid_response)

    monkeypatch.setattr(comparison.litellm, "acompletion", fake_acompletion)

    with pytest.raises(comparison.ComparisonError, match="CV evidence"):
        asyncio.run(comparison.compare_texts(CV_TEXT, JD_TEXT))

    assert len(requests) == 1


def test_compare_texts_surfaces_provider_failure_without_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MODEL_NAME", "test-provider/test-model")
    requests: list[dict[str, object]] = []

    async def failing_acompletion(**kwargs: object) -> SimpleNamespace:
        requests.append(kwargs)
        raise comparison.litellm.exceptions.APIError(
            status_code=500,
            message="provider unavailable",
            llm_provider="test-provider",
            model="test-model",
        )

    monkeypatch.setattr(comparison.litellm, "acompletion", failing_acompletion)

    with pytest.raises(comparison.ComparisonError, match="provider request failed"):
        asyncio.run(comparison.compare_texts(CV_TEXT, JD_TEXT))

    assert len(requests) == 1


def test_compare_texts_surfaces_invalid_response_without_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MODEL_NAME", "test-provider/test-model")
    requests: list[dict[str, object]] = []

    async def malformed_acompletion(**kwargs: object) -> SimpleNamespace:
        requests.append(kwargs)
        return _response("not-json")

    monkeypatch.setattr(comparison.litellm, "acompletion", malformed_acompletion)

    with pytest.raises(comparison.ComparisonError, match="invalid comparison"):
        asyncio.run(comparison.compare_texts(CV_TEXT, JD_TEXT))

    assert len(requests) == 1
