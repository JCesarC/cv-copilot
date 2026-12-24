"""Compare a CV with the base CV by content.

A tailored CV reorders its lines on purpose, and a textual diff shows every moved line as deleted
and added. Here each line of the CV is paired with the most similar one of the base CV, wherever it
is, so what the maintainer reads is what changed and not what moved.
"""

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

SIMILAR = 0.5
"""Share of common words (F1) from which two lines say the same thing in another way. Below it, a
line is new: showing an unrelated text as its old version would hide that."""

_HEADING = re.compile(r"(#{1,6})\s+(.*?)\s*#*$")
_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s+(.*)")
_RULE = re.compile(r"\s*([-*_])(?:\s*\1){2,}\s*")
_ESCAPE = re.compile(r"\\([^\w\s])")
_LINK = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")
_EMPHASIS = re.compile(r"\*+|`+|(?<!\w)_+|_+(?!\w)")
# "2022 to 2024", "2022-2024" and the same with a longer dash are ways to write the same range.
_RANGE = re.compile(r"(\d{4})\s*(?:[-\u2013\u2014]|\b(?:to|a|al)\b)\s*(?=\w)", re.IGNORECASE)
_PUNCTUATION = ".,;:()[]{}\"'|\u2013\u2014-\u201c\u201d"


class Change(StrEnum):
    SAME = "same"
    CHANGED = "changed"
    NEW = "new"


@dataclass(frozen=True)
class Passage:
    """A heading, a list item or a paragraph."""

    text: str
    section: str | None = None
    """None for what is above the first section: the name and the contact details."""
    entry: str | None = None
    """The job or project it belongs to."""
    is_entry: bool = False
    """Whether it is the heading of a job or project."""


@dataclass(frozen=True)
class ComparedPassage:
    passage: Passage
    change: Change
    base: Passage | None = None
    """Its pair in the base CV. Only a new passage has none."""
    moved: bool = False
    """Whether the base CV has it under another job or project."""


@dataclass(frozen=True)
class CVDiff:
    passages: tuple[ComparedPassage, ...]
    """The whole CV, in its order."""
    left_out: tuple[Passage, ...]
    """What only the base CV has."""

    def count(self, change: Change) -> int:
        return sum(item.change is change for item in self.passages)


def compare(base_markdown: str | None, cv_markdown: str) -> CVDiff:
    """Without a base CV, everything is new."""
    cv = read_passages(cv_markdown)
    base = read_passages(base_markdown) if base_markdown is not None else ()
    pairs = _pair(base, cv)
    # The base heading of each job or project of the CV. Two jobs may share a line of text, and a
    # result that changes employer is not the same claim.
    entries = {cv[i].text: base[j].text for i, j in pairs.items() if cv[i].is_entry}

    compared = []
    for i, passage in enumerate(cv):
        if i not in pairs:
            compared.append(ComparedPassage(passage, Change.NEW))
            continue
        old = base[pairs[i]]
        moved = (
            passage.entry is not None
            and old.entry is not None
            and entries.get(passage.entry) != old.entry
        )
        same = not moved and _words(passage.text) == _words(old.text)
        compared.append(
            ComparedPassage(passage, Change.SAME if same else Change.CHANGED, old, moved)
        )
    used = set(pairs.values())
    return CVDiff(
        passages=tuple(compared),
        left_out=tuple(passage for j, passage in enumerate(base) if j not in used),
    )


def read_passages(markdown: str) -> tuple[Passage, ...]:
    """Split a CV written in Markdown.

    If the first heading is a level 1, it is the name. The highest level among the others is the one
    of the sections, and any level below them is a job or a project.
    """
    blocks = list(_blocks(markdown))
    levels = [level for level, _ in blocks if level]
    name_pending = levels[:1] == [1]
    section_level = min(levels[name_pending:], default=0)
    passages: list[Passage] = []
    section = entry = None
    for level, text in blocks:
        if level and name_pending:
            name_pending = False
            passages.append(Passage(text))
        elif level and level == section_level:
            section, entry = text, None
        elif level:
            entry = text
            passages.append(Passage(text, section, is_entry=True))
        else:
            passages.append(Passage(text, section, entry))
    return tuple(passages)


def _blocks(markdown: str) -> Iterator[tuple[int, str]]:
    """Level and text of each block. The level is 0 for everything that is not a heading."""
    open_block: list[str] = []

    def close() -> Iterator[tuple[int, str]]:
        if open_block:
            yield 0, _plain(" ".join(open_block))
            open_block.clear()

    for line in markdown.splitlines():
        if not line.strip() or _RULE.fullmatch(line):
            yield from close()
        elif heading := _HEADING.fullmatch(line.strip()):
            yield from close()
            yield len(heading[1]), _plain(heading[2])
        elif item := _ITEM.fullmatch(line):
            yield from close()
            open_block.append(item[1].strip())
        else:
            open_block.append(line.strip())  # A long line that goes on in the next one.
    yield from close()


def _plain(text: str) -> str:
    text = _LINK.sub(r"\1 \2", text)
    # Escaped symbols are text and not marks, so they are set apart while the marks are removed.
    escaped: list[str] = []

    def keep(match: re.Match[str]) -> str:
        escaped.append(match[1])
        return "\0"

    text = _EMPHASIS.sub("", _ESCAPE.sub(keep, text))
    return re.sub("\0", lambda _: escaped.pop(0), text)


def _words(text: str) -> tuple[str, ...]:
    """What has to be equal for two passages to say the same: not case, dashes or a final period."""
    words = (word.strip(_PUNCTUATION) for word in _RANGE.sub(r"\1 ", text).casefold().split())
    return tuple(word for word in words if word)


def _pair(base: Sequence[Passage], cv: Sequence[Passage]) -> Mapping[int, int]:
    """Pair each passage of the CV with at most one of the base, the most similar first."""
    base_words = [Counter(_words(passage.text)) for passage in base]
    cv_words = [Counter(_words(passage.text)) for passage in cv]
    candidates = [
        (-similarity, i, j)
        for i, passage in enumerate(cv)
        for j, old in enumerate(base)
        # The name and the contact details only pair with each other, and headings with headings.
        if passage.is_entry is old.is_entry
        and (passage.section is None) is (old.section is None)
        and (similarity := _similarity(cv_words[i], base_words[j])) >= SIMILAR
    ]
    pairs: dict[int, int] = {}
    used: set[int] = set()

    def take(ordered: Iterable[tuple[float, int, int]]) -> None:
        for _, i, j in ordered:
            if i not in pairs and j not in used:
                pairs[i] = j
                used.add(j)

    take(sorted(item for item in candidates if cv[item[1]].is_entry))
    same_entry = {(cv[i].text, base[j].text) for i, j in pairs.items()}

    def closest(item: tuple[float, int, int]) -> tuple[object, ...]:
        # Between two equal lines, the one of the same job: each job keeps its own.
        difference, i, j = item
        return difference, (cv[i].entry, base[j].entry) not in same_entry, i, j

    take(sorted((item for item in candidates if not cv[item[1]].is_entry), key=closest))
    return pairs


def _similarity(a: Counter[str], b: Counter[str]) -> float:
    total = a.total() + b.total()
    return 2 * (a & b).total() / total if total else 0.0


def describe_diff(diff: CVDiff) -> Iterator[str]:
    """The whole CV with a mark on each line, and then what is only in the base CV."""
    marks = {Change.SAME: "=", Change.CHANGED: "~", Change.NEW: "+"}
    section = None
    for item in diff.passages:
        passage = item.passage
        if passage.section != section:
            section = passage.section
            yield ""
            yield str(section)
        indent = "    " if passage.entry else "  "
        yield f"{indent}{marks[item.change]} {passage.text}"
        if item.base and item.change is Change.CHANGED:
            if _words(item.base.text) != _words(passage.text):
                yield f"{indent}    was: {item.base.text}"
            if item.moved:
                yield f"{indent}    was under: {item.base.entry}"
    if diff.left_out:
        yield ""
        yield f"ONLY IN YOUR BASE CV ({len(diff.left_out)})"
        for old in diff.left_out:
            place = " / ".join(part for part in (old.section, old.entry) if part)
            yield f"  - {old.text}" + (f"  [{place}]" if place else "")
