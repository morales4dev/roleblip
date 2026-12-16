from email.message import EmailMessage

from roleblip.gmail.links import LinkedInJobLink, extract_job_links


def test_extracts_plain_and_html_links_and_deduplicates_by_job_id():
    message = EmailMessage()
    message.set_content(
        "New job: https://www.linkedin.com/jobs/view/123?trackingId=plain&refId=one"
    )
    message.add_alternative(
        '<a href="https://www.linkedin.com/jobs/view/123?trackingId=html&amp;refId=two">same</a>'
        '<a href="https://www.linkedin.com/jobs/view/456?trackingId=other">another</a>',
        subtype="html",
    )

    links = extract_job_links(message.as_bytes())

    assert links == [
        LinkedInJobLink(
            job_id="123",
            url="https://www.linkedin.com/jobs/view/123?trackingId=plain&refId=one",
        ),
        LinkedInJobLink(
            job_id="456",
            url="https://www.linkedin.com/jobs/view/456?trackingId=other",
        ),
    ]


def test_extracts_html_entities_in_link_targets():
    message = EmailMessage()
    message.set_content(
        '<a href="https://www.linkedin.com/jobs/view/987?trackingId=a&amp;b=c">job</a>',
        subtype="html",
    )

    assert extract_job_links(message.as_bytes()) == [
        LinkedInJobLink(
            job_id="987",
            url="https://www.linkedin.com/jobs/view/987?trackingId=a&b=c",
        )
    ]


def test_rejects_non_linkedin_hosts_and_unsupported_job_routes():
    message = EmailMessage()
    message.set_content(
        " ".join(
            [
                "https://linkedin.com.evil.example/jobs/view/123",
                "https://evil.example/jobs/view/456",
                "https://www.linkedin.com/jobs/view/not-a-number",
                "https://www.linkedin.com/jobs/collections/recommended/789",
            ]
        )
    )

    assert extract_job_links(message.as_bytes()) == []


def test_message_without_supported_links_returns_empty_list():
    message = EmailMessage()
    message.set_content("This alert did not contain a direct job link.")

    assert extract_job_links(message.as_bytes()) == []


def test_parser_diagnostics_count_candidates_and_rejections_without_private_data():
    message = EmailMessage()
    message.set_content(
        "Private body https://www.linkedin.com/jobs/view/123?tracking=private "
        "https://www.linkedin.com/jobs/collections/recommended"
    )
    message.add_alternative(
        '<a href="https://www.linkedin.com/jobs/view/123">duplicate</a>'
        '<a href="ftp://www.linkedin.com/jobs/view/123">scheme</a>'
        '<a href="https://private.example/jobs/view/123">host</a>'
        '<a href="https://user:secret@www.linkedin.com/jobs/view/123">authority</a>'
        '<a href="https://[broken">malformed</a>'
        '<a href="https://www.linkedin.com/jobs/view/not-a-number">path</a>',
        subtype="html",
    )
    events: list[str] = []

    links = extract_job_links(message.as_bytes(), diagnostic=events.append)

    assert links == [
        LinkedInJobLink(
            job_id="123",
            url="https://www.linkedin.com/jobs/view/123?tracking=private",
        )
    ]
    assert len(events) == 1
    for field in (
        "event=parser_summary",
        "plain_parts=1",
        "html_parts=1",
        "candidates=8",
        "accepted=2",
        "unique_jobs=1",
        "rejected_invalid_url=2",
        "rejected_host=1",
        "rejected_authority=1",
        "rejected_path=2",
    ):
        assert field in events[0]
    for private in ("Private body", "linkedin.com", "private.example", "secret", "123"):
        assert private not in events[0]
