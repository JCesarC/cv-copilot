"""Rule 4: organizations, titles and dates must match the facts that a line cites.

A line is free text, so an invented employer cannot be looked up in a list. The check works the
other way around: every word that looks like a name must appear in the cited facts. Unknown names
are rejected, whatever they are.

What it cannot see is left to the judge (rule 5): an unknown one-word name that opens a sentence
("Globex migration to the cloud") looks the same as a verb.
"""

import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date

from copilot.domain import (
    DatePrecision,
    DraftLine,
    FactInput,
    FactKind,
    LineRule,
    Rejection,
    Section,
)
from copilot.validation.dates import DateMention, Period, find_periods
from copilot.validation.names import Span, blank, cited_names, find_names, technology_names

LocalizedTitle = tuple[FactInput, str]
"""A cited fact and its title in the language of an approved variant."""

_LEVELS = frozenset(
    {
        "senior",
        "sr",
        "ssr",
        "junior",
        "jr",
        "mid",
        "lead",
        "principal",
        "staff",
        "chief",
        "head",
        "associate",
        "líder",
        "jefe",
        "jefa",
    }
)
_TITLE_NOUNS = frozenset(
    {
        "engineer",
        "developer",
        "programmer",
        "architect",
        "manager",
        "director",
        "analyst",
        "consultant",
        "administrator",
        "scientist",
        "lead",
        "head",
        "officer",
        "founder",
        "cofounder",
        "intern",
        "ingeniero",
        "ingeniera",
        "desarrollador",
        "desarrolladora",
        "programador",
        "programadora",
        "arquitecto",
        "arquitecta",
        "gerente",
        "directora",
        "analista",
        "consultor",
        "consultora",
        "administrador",
        "administradora",
        "científico",
        "científica",
        "líder",
        "jefe",
        "jefa",
        "becario",
        "becaria",
        "fundador",
        "fundadora",
        "bachelor",
        "master",
        "doctorate",
        "phd",
        "mba",
        "licenciatura",
        "maestría",
        "doctorado",
    }
)

# What a headline can say without a fact: the field and the kind of work. It is a closed list, so
# that a level, a management position or an employer cannot get in as part of a new position name.
_POSITION_WORDS = frozenset(
    {
        *("software", "back", "front", "end", "backend", "frontend", "full", "stack", "fullstack"),
        *("web", "mobile", "cloud", "platform", "devops", "data", "ai", "ml"),
        *("engineer", "developer", "programmer"),
        *("ingeniero", "ingeniera", "desarrollador", "desarrolladora", "programador"),
        *("programadora", "móvil", "nube", "plataforma", "datos", "ia"),
        *("and", "y", "e", "de", "del"),
    }
)

_WORD = re.compile(r"[^\W_]+(?:[.'’][^\W_]+)*[+#]*")  # noqa: RUF001
_SENTENCE_START = re.compile(r"(?:^|[.!?]\s|\n)\W*$")
_LIST_SEPARATOR = re.compile(r"[,;|/•·&(–—-]")  # noqa: RUF001
_IN_PROGRESS = re.compile(
    r"\b(?:in progress|ongoing|expected|present|currently|pursuing|studying"
    r"|en curso|en progreso|cursando|actualidad|actualmente|presente)\b",
    re.IGNORECASE,
)
_EXPIRY = re.compile(r"\b(?:expir|valid|válid|venc|vigen)", re.IGNORECASE)
_PRECISION_ORDER = {DatePrecision.YEAR: 0, DatePrecision.MONTH: 1, DatePrecision.DAY: 2}


@dataclass(frozen=True)
class _Word:
    text: str
    start: int
    end: int

    @property
    def key(self) -> str:
        """What is compared: "Acme's" is Acme and "APIs" is API."""
        text = re.sub(r"['’]s$", "", self.text)  # noqa: RUF001
        return re.sub(r"(?<=[A-Z]{2})s$", "", text).casefold()


def _words(text: str) -> list[_Word]:
    return [_Word(match.group(), *match.span()) for match in _WORD.finditer(text)]


def _keys(texts: Iterable[str | None]) -> set[str]:
    return {word.key for text in texts if text for word in _words(text)}


def check_identity(
    line: DraftLine, facts: Sequence[FactInput], localized_titles: Sequence[LocalizedTitle] = ()
) -> Rejection | None:
    """Reject the line if a name, a title or a date in it does not come from `facts`."""
    titles = {fact.title for fact in facts if fact.title} | {title for _, title in localized_titles}
    claims: tuple[str, ...]
    if line.section == Section.HEADLINE:
        claims = tuple(_unsupported_in_headline(line.text, facts, titles))
    else:
        is_summary = line.section == Section.SUMMARY
        claims = (
            *_unsupported_titles(line.text, facts, titles, is_summary=is_summary),
            *_unsupported_names(line.text, facts, titles),
        )
    problems = [
        *_unsupported_dates(line.text, facts),
        *_unfinished_studies(line.text, facts, localized_titles),
        *claims,
    ]
    if not problems:
        return None
    return Rejection(rule=LineRule.IDENTITY, reason="; ".join(problems))


# Dates


def _unsupported_dates(text: str, facts: Sequence[FactInput]) -> Iterator[str]:
    # A name can contain a year, such as an organization called "Expo 2020".
    dated = blank(text, find_names(text, cited_names(facts)))
    expiry_is_named = _EXPIRY.search(text) is not None
    for period in find_periods(dated):
        if _is_supported(period, facts, expiry_is_named):
            continue
        written = text[period.start : period.end]
        hint = ""
        if period.last is None and period.first.precision is DatePrecision.YEAR:
            hint = " (a quantity needs its thousands separator, as in 2,000)"
        yield f"'{written}' does not match the dates of the cited facts{hint}"


def _is_supported(period: Period, facts: Sequence[FactInput], expiry_is_named: bool) -> bool:
    if period.last is None and not period.ongoing:
        return any(
            _shows(period.first, value, fact)
            for fact in facts
            for value in (
                fact.start_date,
                fact.end_date,
                # An expiry date on its own would read as the date of issue.
                fact.expires_on if expiry_is_named else None,
            )
        )
    if period.last is not None and any(
        _shows(period.first, fact.end_date, fact) and _shows(period.last, fact.expires_on, fact)
        for fact in facts
    ):
        return True
    # Both ends must belong to the same position. Otherwise the start of one job and the end of
    # another would add up to a longer one.
    return any(
        _shows(period.first, first.start_date, first)
        and _position(first) == _position(last)
        and (
            last.start_date is not None and last.end_date is None
            if period.last is None
            else _shows(period.last, last.end_date, last)
        )
        for first in facts
        for last in facts
    )


def _shows(mention: DateMention, value: date | None, fact: FactInput) -> bool:
    if value is None or fact.date_precision is None:
        return False
    if _PRECISION_ORDER[mention.precision] > _PRECISION_ORDER[fact.date_precision]:
        return False
    return (
        mention.year == value.year
        and mention.month in (None, value.month)
        and mention.day in (None, value.day)
    )


def _position(fact: FactInput) -> tuple[str, str]:
    return (fact.organization or "").casefold(), (fact.title or "").casefold()


def _unfinished_studies(
    text: str, facts: Sequence[FactInput], localized_titles: Sequence[LocalizedTitle]
) -> Iterator[str]:
    """A degree or course without an end date must not read as completed."""
    if _IN_PROGRESS.search(text):
        return
    for fact in facts:
        if fact.kind not in (FactKind.EDUCATION, FactKind.COURSE) or fact.end_date is not None:
            continue
        titles = {title for owner, title in localized_titles if owner is fact}
        if fact.title:
            titles.add(fact.title)
        if find_names(text, titles):
            yield f"'{fact.title}' is in progress and the line does not say so"


# Titles


def _unsupported_titles(
    text: str, facts: Sequence[FactInput], titles: set[str], *, is_summary: bool
) -> Iterator[str]:
    """Titles have to match whole: "Senior Backend Engineer" is not "Backend Engineer"."""
    organization_words = _keys(fact.organization for fact in facts)
    title_words = _keys(titles)
    title_spans = find_names(text, titles)
    # "Secrets Manager" is a technology, not a position.
    text = blank(
        text, find_names(text, technology_names(t for fact in facts for t in fact.technologies))
    )
    words = _words(text)
    seen: set[int] = set()
    for index, word in enumerate(words):
        if index in seen or word.key not in _TITLE_NOUNS:
            continue
        phrase = _title_phrase(text, words, index)
        has_level = any(words[i].key in _LEVELS for i in phrase if i != index)
        is_description = (
            word.text[0].islower()
            or _reads_as_a_verb(text, word)
            or (is_summary and _describes_the_person(text, words, index, phrase))
        )
        if not has_level and is_description:
            continue
        seen.update(phrase)
        span = next((s for s in title_spans if s[0] <= word.start and word.end <= s[1]), None)
        if span:
            extra = [words[i] for i in phrase if not _inside(words[i], span)]
            supported = not any(w.key in _LEVELS for w in extra)
        else:
            claimed = [words[i] for i in phrase if words[i].key not in organization_words]
            supported = len(claimed) == 1 and word.key in title_words
        if not supported:
            written = text[words[phrase[0]].start : words[phrase[-1]].end]
            yield f"'{written}' is not a title of the cited facts"


def _unsupported_in_headline(
    text: str, facts: Sequence[FactInput], titles: set[str]
) -> Iterator[str]:
    """A headline says what somebody does, not which job they held, so rule 4 has an exception.

    "Backend Engineer" passes even if no job had that title. Every other word has to come from the
    cited facts, and a level or another position only as part of an exact title of one of them.
    Unlike in a sentence, a capital letter at the start excuses nothing.
    """
    remaining = blank(text, find_names(text, cited_names(facts) | titles))
    evidence = _evidence(facts, titles) - _LEVELS - _TITLE_NOUNS
    unknown = [
        word.text
        for word in _words(remaining)
        if word.key not in _POSITION_WORDS | evidence and not word.text[0].isdigit()
    ]
    if unknown:
        yield f"words that a headline cannot take from the cited facts: {', '.join(unknown)}"


def _inside(word: _Word, span: Span) -> bool:
    return span[0] <= word.start and word.end <= span[1]


def _reads_as_a_verb(text: str, word: _Word) -> bool:
    """ "Lead a team" and "Head the project" open a sentence with a verb."""
    return word.key in _LEVELS and _opens_sentence(text, word)


def _describes_the_person(
    text: str, words: Sequence[_Word], index: int, phrase: Sequence[int]
) -> bool:
    """ "Ingeniera de software con..." opens a summary like "Software engineer with..." does.

    The capital letter belongs to the sentence. Whether the facts show that work is for the judge.
    """
    others = (words[i] for i in phrase if i != index)
    return _opens_sentence(text, words[index]) and all(w.text[0].islower() for w in others)


def _title_phrase(text: str, words: Sequence[_Word], index: int) -> list[int]:
    """The words around a title noun that belong to the same title."""

    def adjacent(left: int, right: int) -> bool:
        return text[words[left].end : words[right].start] in (" ", "-")

    first = index
    reach = index
    for candidate in range(index - 1, max(index - 4, -1), -1):
        if not adjacent(candidate, candidate + 1):
            break
        reach = candidate
        if words[candidate].key in _LEVELS:
            first = candidate
    while first > reach and words[first - 1].text[0].isupper():
        first -= 1
    last = index
    while last + 1 < len(words) and adjacent(last, last + 1):
        following = words[last + 1]
        is_link = following.key in ("of", "de") and last + 2 < len(words)
        if is_link and adjacent(last + 1, last + 2):
            last += 2
        elif following.text[0].isupper() or following.key in _LEVELS:
            last += 1
        else:
            break
    return list(range(first, last + 1))


# Names


def _unsupported_names(text: str, facts: Sequence[FactInput], titles: set[str]) -> Iterator[str]:
    spans = find_names(text, cited_names(facts) | titles)
    remaining = blank(text, spans)
    remaining = blank(remaining, ((p.start, p.end) for p in find_periods(remaining)))
    evidence = _evidence(facts, titles)
    unknown = [
        word.text
        for word in _words(remaining)
        if word.key not in evidence and _looks_like_a_name(text, word)
    ]
    if unknown:
        yield f"names that are not in the cited facts: {', '.join(unknown)}"


def _evidence(facts: Sequence[FactInput], titles: set[str]) -> set[str]:
    """The words of the cited facts."""
    return _keys(titles) | _keys(
        value
        for fact in facts
        for value in (
            fact.summary,
            fact.context,
            fact.organization,
            *technology_names(fact.technologies),
            *(metric.label for metric in fact.metrics),
            *(metric.unit for metric in fact.metrics),
        )
    )


def _looks_like_a_name(text: str, word: _Word) -> bool:
    if word.text[0].isdigit():
        return False  # "40ms" is for rule 2.
    if any(char.isupper() or char.isdigit() for char in word.text[1:]):
        return True  # AWS, gRPC, GraphQL, EC2
    return word.text[0].isupper() and not _opens_sentence(text, word)


def _opens_sentence(text: str, word: _Word) -> bool:
    """Whether the capital letter is only there because a sentence starts.

    The first item of a list ("Kubernetes, Docker") also comes first, but it is a name.
    """
    if not _SENTENCE_START.search(text[: word.start]):
        return False
    following = next(iter(_words(text[word.end :])), None)
    if following is None:
        return False
    gap = text[word.end :][: following.start]
    return not (following.text[0].isupper() and _LIST_SEPARATOR.search(gap))
