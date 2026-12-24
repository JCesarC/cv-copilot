"""Read a posting from the public API of Greenhouse, Lever or Ashby (docs/spec.md, section 6).

The address that the user or a model gives is never requested. It is only parsed, and the request
goes to the API of the board that it names, so a link cannot make the copilot call anything else.
See docs/adr/0016-read-postings-from-job-board-apis.md.
"""

import json
import re
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, unquote, urlsplit

import httpx2
from pydantic import BaseModel, ValidationError

from copilot.domain import PostingSource

MAX_TEXT = 40_000
"""The longest posting that is sent to the model, as in the MCP tool for pasted text."""

_MAX_BYTES = 20_000_000
"""Ashby answers with every posting of a company at once, a few megabytes for a large one."""
_TIMEOUT_SECONDS = 20.0

_SUPPORTED = (
    "only links of Greenhouse (job-boards.greenhouse.io), Lever (jobs.lever.co) and Ashby"
    " (jobs.ashbyhq.com) can be read. Paste the text of the posting instead"
)
_GREENHOUSE_HOSTS = (
    "job-boards.greenhouse.io",
    "job-boards.eu.greenhouse.io",
    "boards.greenhouse.io",
    "boards.eu.greenhouse.io",
)
_BOARD = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]*")
_NUMBER = re.compile(r"[0-9]+")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class JobBoardError(Exception):
    """The posting of a link cannot be read. The message says what to do."""


@dataclass(frozen=True)
class PostingLink:
    """One posting of one board, as a link names it."""

    source: PostingSource
    board: str
    job_id: str
    eu: bool = False

    @property
    def url(self) -> str:
        """The address of the posting, without tracking parameters or the application form."""
        eu = ".eu" if self.eu else ""
        board = quote(self.board)
        match self.source:
            case PostingSource.GREENHOUSE:
                return f"https://job-boards{eu}.greenhouse.io/{board}/jobs/{self.job_id}"
            case PostingSource.LEVER:
                return f"https://jobs{eu}.lever.co/{board}/{self.job_id}"
            case _:
                return f"https://jobs.ashbyhq.com/{board}/{self.job_id}"

    @property
    def api_url(self) -> str:
        board = quote(self.board)
        match self.source:
            case PostingSource.GREENHOUSE:
                # One API serves the boards of both regions.
                return f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{self.job_id}"
            case PostingSource.LEVER:
                eu = ".eu" if self.eu else ""
                return f"https://api{eu}.lever.co/v0/postings/{board}/{self.job_id}"
            case _:
                return f"https://api.ashbyhq.com/posting-api/job-board/{board}"


@dataclass(frozen=True)
class FetchedPosting:
    """A posting as its board publishes it. `text` is what gets analyzed and stored."""

    source: PostingSource
    url: str
    title: str
    company: str | None
    location: str | None
    text: str


def is_url(value: str) -> bool:
    return value.strip().lower().startswith(("http://", "https://"))


def parse_posting_url(url: str) -> PostingLink:
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
    except ValueError:
        raise JobBoardError(_SUPPORTED) from None
    if parts.scheme not in ("http", "https"):
        raise JobBoardError(_SUPPORTED)
    path = [unquote(segment) for segment in parts.path.split("/") if segment]

    board = job_id = ""
    identifier = _UUID
    if host in _GREENHOUSE_HOSTS:
        source, identifier = PostingSource.GREENHOUSE, _NUMBER
        if path == ["embed", "job_app"]:
            query = parse_qs(parts.query)
            board, job_id = query.get("for", [""])[0], query.get("token", [""])[0]
        elif len(path) >= 3 and path[1] == "jobs":
            board, job_id = path[0], path[2]
    elif host in ("jobs.lever.co", "jobs.eu.lever.co"):
        source = PostingSource.LEVER
        if len(path) >= 2:
            board, job_id = path[0], path[1].lower()
    elif host == "jobs.ashbyhq.com":
        source = PostingSource.ASHBY
        if len(path) >= 2:
            board, job_id = path[0], path[1].lower()
    else:
        raise JobBoardError(_SUPPORTED)

    if not _BOARD.fullmatch(board) or not identifier.fullmatch(job_id):
        raise JobBoardError(
            f"this link does not name one posting of a {source} board. Open the posting and copy"
            " its address, or paste its text"
        )
    return PostingLink(source, board, job_id, eu=".eu." in host)


class _GreenhouseLocation(BaseModel):
    name: str | None = None


class _GreenhouseJob(BaseModel):
    title: str
    company_name: str | None = None
    location: _GreenhouseLocation | None = None
    content: str
    """HTML, with its own characters escaped."""


class _LeverCategories(BaseModel):
    location: str | None = None


class _LeverList(BaseModel):
    text: str = ""
    content: str = ""


class _LeverJob(BaseModel):
    text: str
    """The title."""
    categories: _LeverCategories = _LeverCategories()
    descriptionPlain: str = ""
    lists: list[_LeverList] = []
    additionalPlain: str = ""
    salaryDescriptionPlain: str = ""


class _AshbyJob(BaseModel):
    id: str
    title: str
    location: str | None = None
    descriptionPlain: str = ""


class _AshbyBoard(BaseModel):
    jobs: list[_AshbyJob]


def fetch_posting(
    link: PostingLink, *, transport: httpx2.BaseTransport | None = None
) -> FetchedPosting:
    data = _get_json(link, transport)
    try:
        match link.source:
            case PostingSource.GREENHOUSE:
                greenhouse = _GreenhouseJob.model_validate(data)
                return _posting(
                    link,
                    title=greenhouse.title,
                    company=greenhouse.company_name,
                    location=greenhouse.location.name if greenhouse.location else None,
                    body=[html_to_text(unescape(greenhouse.content))],
                )
            case PostingSource.LEVER:
                lever = _LeverJob.model_validate(data)
                return _posting(
                    link,
                    title=lever.text,
                    company=None,
                    location=lever.categories.location,
                    body=[
                        _plain(lever.descriptionPlain),
                        *(
                            f"{item.text.strip()}\n{html_to_text(item.content)}"
                            for item in lever.lists
                        ),
                        _plain(lever.salaryDescriptionPlain),
                        _plain(lever.additionalPlain),
                    ],
                )
            case _:
                jobs = _AshbyBoard.model_validate(data).jobs
                ashby = next((job for job in jobs if job.id.lower() == link.job_id), None)
                if ashby is None:
                    raise _not_found(link)
                return _posting(
                    link,
                    title=ashby.title,
                    company=None,
                    location=ashby.location,
                    body=[_plain(ashby.descriptionPlain)],
                )
    except ValidationError:
        raise JobBoardError(
            f"{link.source} answered something unexpected. Paste the text of the posting instead"
        ) from None


def _get_json(link: PostingLink, transport: httpx2.BaseTransport | None) -> object:
    body = bytearray()
    try:
        # Redirects are not followed: the request never leaves the host of the API.
        with (
            httpx2.Client(transport=transport, timeout=_TIMEOUT_SECONDS) as client,
            client.stream("GET", link.api_url) as response,
        ):
            if response.status_code == 404:
                raise _not_found(link)
            if response.status_code != 200:
                raise JobBoardError(
                    f"{link.source} answered HTTP {response.status_code}. Try again later, or"
                    " paste the text of the posting"
                )
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > _MAX_BYTES:
                    raise JobBoardError(
                        f"the answer of {link.source} is too large. Paste the text of the posting"
                    )
    except httpx2.HTTPError as error:
        raise JobBoardError(
            f"{link.source} could not be reached ({type(error).__name__}). Try again, or paste the"
            " text of the posting"
        ) from error
    try:
        return json.loads(bytes(body))
    except ValueError:
        raise JobBoardError(
            f"{link.source} answered something unexpected. Paste the text of the posting instead"
        ) from None


def _not_found(link: PostingLink) -> JobBoardError:
    return JobBoardError(
        f"{link.source} has no posting at this link. It may be closed: if you still have its text,"
        " paste it"
    )


def _posting(
    link: PostingLink,
    *,
    title: str,
    company: str | None,
    location: str | None,
    body: list[str],
) -> FetchedPosting:
    title = title.strip()
    company = (company or "").strip() or None
    location = (location or "").strip() or None
    description = "\n\n".join(part for part in body if part.strip())
    if not description:
        raise JobBoardError(f"the posting on {link.source} has no description. Paste its text")
    header = [title]
    if company:
        header.append(f"Company: {company}")
    if location:
        header.append(f"Location: {location}")
    text = ("\n".join(header) + "\n\n" + description).strip()
    if len(text) > MAX_TEXT:
        raise JobBoardError(
            f"the posting has {len(text)} characters and the limit is {MAX_TEXT}. Paste the parts"
            " that describe the job"
        )
    return FetchedPosting(link.source, link.url, title, company, location, text)


_BLOCKS = frozenset(
    [
        "address",
        "article",
        "blockquote",
        "br",
        "dd",
        "div",
        "dl",
        "dt",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "ol",
        "p",
        "section",
        "table",
        "tr",
        "ul",
    ]
)
_HIDDEN = frozenset(["script", "style"])


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _HIDDEN:
            self._hidden += 1
        elif tag == "li":
            self.parts.append("\n- ")
        elif tag in _BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _HIDDEN:
            self._hidden = max(0, self._hidden - 1)
        elif tag in _BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._hidden:
            # Line breaks in the source of a page are only spaces.
            self.parts.append(re.sub(r"\s+", " ", data))


def html_to_text(html: str) -> str:
    """The words of a piece of HTML, with one line for each paragraph and each list item."""
    parser = _Text()
    parser.feed(html)
    parser.close()
    # A paragraph inside a list item would leave the dash alone on its line.
    text = re.sub(r"(?m)^- *\n+", "- ", _plain("".join(parser.parts)))
    # The items of a list are often paragraphs, and would end up apart.
    return re.sub(r"(?m)^(- .*)\n\n(?=- )", r"\1\n", text)


def _plain(text: str) -> str:
    """Plain text with single spaces and no more than one empty line in a row."""
    lines = (re.sub(r"[^\S\n]+", " ", line).strip() for line in text.splitlines())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
