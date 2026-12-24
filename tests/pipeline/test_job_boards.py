"""Links of job boards, and the answers of their APIs made up in their shape."""

from typing import Any

import httpx2
import pytest

from copilot.domain import PostingSource
from copilot.pipeline.job_boards import (
    MAX_TEXT,
    JobBoardError,
    PostingLink,
    fetch_posting,
    html_to_text,
    parse_posting_url,
)

UUID = "0f8b6c1e-1111-4222-8333-944455556666"
GREENHOUSE = PostingLink(PostingSource.GREENHOUSE, "initech", "123")
LEVER = PostingLink(PostingSource.LEVER, "initech", UUID)
ASHBY = PostingLink(PostingSource.ASHBY, "initech", UUID)


@pytest.mark.parametrize(
    ("url", "link", "api"),
    [
        (
            "https://job-boards.greenhouse.io/initech/jobs/123?gh_src=abc",
            GREENHOUSE,
            "https://boards-api.greenhouse.io/v1/boards/initech/jobs/123",
        ),
        (
            "https://boards.greenhouse.io/embed/job_app?for=initech&token=123",
            GREENHOUSE,
            "https://boards-api.greenhouse.io/v1/boards/initech/jobs/123",
        ),
        (
            "https://job-boards.eu.greenhouse.io/initech/jobs/123",
            PostingLink(PostingSource.GREENHOUSE, "initech", "123", eu=True),
            "https://boards-api.greenhouse.io/v1/boards/initech/jobs/123",
        ),
        (
            f" https://jobs.lever.co/initech/{UUID}/apply ",
            LEVER,
            f"https://api.lever.co/v0/postings/initech/{UUID}",
        ),
        (
            f"https://jobs.eu.lever.co/initech/{UUID}",
            PostingLink(PostingSource.LEVER, "initech", UUID, eu=True),
            f"https://api.eu.lever.co/v0/postings/initech/{UUID}",
        ),
        (
            f"https://jobs.ashbyhq.com/Initech%20Labs/{UUID.upper()}/application",
            PostingLink(PostingSource.ASHBY, "Initech Labs", UUID),
            "https://api.ashbyhq.com/posting-api/job-board/Initech%20Labs",
        ),
    ],
)
def test_a_link_names_a_board_and_a_posting(url: str, link: PostingLink, api: str) -> None:
    assert parse_posting_url(url) == link
    assert link.api_url == api
    assert parse_posting_url(link.url) == link


@pytest.mark.parametrize(
    "url",
    [
        "https://www.linkedin.com/jobs/view/123",
        "https://initech.example/careers?gh_jid=123",
        "http://localhost:5432/initech/jobs/123",
        "https://job-boards.greenhouse.io.evil.example/initech/jobs/123",
        "https://job-boards.greenhouse.io@evil.example/initech/jobs/123",
        "file:///etc/passwd",
        "https://job-boards.greenhouse.io/initech",
        "https://job-boards.greenhouse.io/initech/jobs/12a",
        "https://job-boards.greenhouse.io/%2e%2e/jobs/123",
        f"https://jobs.lever.co/initech%2Fother/{UUID}",
        "https://jobs.ashbyhq.com/initech",
        "https://[",
    ],
)
def test_other_addresses_are_rejected(url: str) -> None:
    with pytest.raises(JobBoardError, match=r"[Pp]aste"):
        parse_posting_url(url)


def answer(data: Any, status: int = 200) -> httpx2.MockTransport:
    return httpx2.MockTransport(lambda request: httpx2.Response(status, json=data))


def test_a_greenhouse_posting_becomes_plain_text() -> None:
    requests: list[str] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(str(request.url))
        return httpx2.Response(
            200,
            json={
                "title": "Backend Engineer ",
                "company_name": "Initech",
                "location": {"name": "Remote"},
                "content": "&lt;h2&gt;About&lt;/h2&gt;&lt;p&gt;We use &lt;b&gt;Postgre&lt;/b&gt;SQL"
                "&amp;nbsp;daily.&lt;/p&gt;&lt;ul&gt;&lt;li&gt;&lt;p&gt;Python&lt;/p&gt;&lt;/li&gt;"
                "&lt;li&gt;R&amp;amp;D work&lt;/li&gt;&lt;/ul&gt;",
            },
        )

    posting = fetch_posting(GREENHOUSE, transport=httpx2.MockTransport(handle))

    assert requests == [GREENHOUSE.api_url]
    assert posting.text == (
        "Backend Engineer\nCompany: Initech\nLocation: Remote\n\n"
        "About\n\nWe use PostgreSQL daily.\n\n- Python\n- R&D work"
    )
    assert (posting.title, posting.company, posting.location) == (
        "Backend Engineer",
        "Initech",
        "Remote",
    )
    assert (posting.source, posting.url) == (PostingSource.GREENHOUSE, GREENHOUSE.url)


def test_a_lever_posting_keeps_its_lists() -> None:
    posting = fetch_posting(
        LEVER,
        transport=answer(
            {
                "text": "Cloud Engineer",
                "categories": {"location": "Lisbon"},
                "descriptionPlain": "We run Initech.\n\u00a0\n",
                "lists": [{"text": "You have:", "content": "<li>Terraform</li><li>AWS</li>"}],
                "additionalPlain": "No agencies.",
            }
        ),
    )

    assert posting.company is None
    assert posting.text == (
        "Cloud Engineer\nLocation: Lisbon\n\nWe run Initech.\n\n"
        "You have:\n- Terraform\n- AWS\n\nNo agencies."
    )


def test_an_ashby_posting_is_found_in_the_board_of_the_company() -> None:
    jobs = [
        {"id": "another", "title": "Designer", "descriptionPlain": "Draw."},
        {"id": UUID, "title": "AI Engineer", "location": "Berlin", "descriptionPlain": "Build."},
    ]

    posting = fetch_posting(ASHBY, transport=answer({"jobs": jobs}))

    assert posting.text == "AI Engineer\nLocation: Berlin\n\nBuild."


@pytest.mark.parametrize(
    ("link", "transport", "message"),
    [
        (LEVER, answer({}, 404), "no posting at this link"),
        (ASHBY, answer({"jobs": []}), "no posting at this link"),
        (LEVER, answer({}, 500), "HTTP 500"),
        (LEVER, answer({"ok": False}), "something unexpected"),
        (
            LEVER,
            httpx2.MockTransport(lambda request: httpx2.Response(200, text="<html>")),
            "something unexpected",
        ),
        (LEVER, answer({"text": "Engineer"}), "no description"),
        (LEVER, answer({"text": "Engineer", "descriptionPlain": "a" * MAX_TEXT}), "the limit is"),
    ],
)
def test_a_posting_that_cannot_be_read(
    link: PostingLink, transport: httpx2.MockTransport, message: str
) -> None:
    with pytest.raises(JobBoardError, match=message):
        fetch_posting(link, transport=transport)


def test_a_redirect_is_not_followed() -> None:
    requests: list[str] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(str(request.url))
        return httpx2.Response(302, headers={"location": "http://localhost/secrets"})

    with pytest.raises(JobBoardError, match="HTTP 302"):
        fetch_posting(LEVER, transport=httpx2.MockTransport(handle))
    assert requests == [LEVER.api_url]


def fail(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError("no network", request=request)


def test_a_board_that_cannot_be_reached() -> None:
    with pytest.raises(JobBoardError, match="could not be reached"):
        fetch_posting(LEVER, transport=httpx2.MockTransport(fail))


def test_scripts_are_not_part_of_the_text() -> None:
    assert html_to_text("<p>Apply</p><script>track()</script><style>p{}</style>") == "Apply"
