import pytest
from requests import Response


@pytest.fixture
def job_html() -> str:
    return """
    <h2 class="top-card-layout__title">Python Developer</h2>
    <a class="topcard__org-name-link">Example</a>
    <span class="topcard__flavor">Example</span>
    <span class="topcard__flavor--bullet">Madrid</span>
    <span class="posted-time-ago__text">2 days ago</span>
    <span class="num-applicants__caption">10 applicants</span>
    <li class="description__job-criteria-item">
      <h3>Employment type</h3><span>Full-time</span>
    </li>
    <div class="show-more-less-html__markup">Build APIs<br>With Python<ul><li>SQL</li></ul></div>
    """


@pytest.fixture
def response_factory(job_html):
    def build(status=200, *, html=None, headers=None, url=None):
        response = Response()
        response.status_code = status
        response._content = (job_html if html is None else html).encode("utf-8")
        response.encoding = "utf-8"
        response.url = url or "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/123"
        response.headers.update(headers or {})
        return response

    return build
