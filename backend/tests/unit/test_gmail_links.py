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
