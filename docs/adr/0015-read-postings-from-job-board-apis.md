# ADR 0015: Read postings from the APIs of the job boards, never from the given address

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC

## Context

Until M1 a posting enters as pasted text. Pasting loses parts of it, and a chat model that relays it
can shorten it. A link is shorter to give, and also reaches the copilot through MCP, where the model
that calls the tool is not trusted and reads pages written by third parties.

Greenhouse, Lever and Ashby publish the postings of their customers through public APIs without a
key. Other sites offer only their HTML pages.

## Decision

- Only links of those three boards are read. Any other link is an error that asks for the text.
- **The given address is never requested.** Code parses the board and the posting ID out of it, and
  builds the request to the fixed API host of the board. Redirects are not followed.
- The result is turned into plain text and follows the same path as pasted text, so the analysis,
  the rules and the evals do not change.

## Options considered

| Option | Why not |
| --- | --- |
| Download any page and extract its text | A tool that fetches whatever a model asks for can be pointed at local or private addresses. Extraction is also unreliable, and many pages need a browser |
| Let the MCP client read the page and pass the text | It is what pasting does: the model decides what arrives |
| Scrape the HTML of the three boards | Their APIs give the same content, documented and stable |

## Consequences

- A company that shows its postings on its own site, even from one of these boards, needs the pasted
  text, or the address of the posting on the board.
- Ashby has no endpoint for one posting, so the whole board of the company is downloaded to read one.
- The board learns which posting was read, as it would from a browser.
- A change in one of the APIs is an error that asks for the text, not a wrong posting.
