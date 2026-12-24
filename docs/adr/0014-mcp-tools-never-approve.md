# ADR 0014: MCP tools never approve, and return only declared fields

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC

## Context

The MCP server lets a chat model search the facts, analyze a posting, generate a CV and record the
application. That model reads postings written by third parties, which can carry instructions, and
it can be wrong on its own. With a hosted client, whatever a tool returns leaves the machine. Desktop
clients are also reported to cancel a tool call after about 60 seconds, which generating a CV can
exceed.

## Decision

- **No tool approves.** Approval stays `copilot approve` in a terminal. No tool edits a fact, a
  variant or the text of a CV either.
- **Every tool returns a model with declared fields**, so contact details and evidence are left out
  by construction. A second pass replaces any copy of them found inside a returned string.
- **`generate_cv` waits 40 seconds, then answers `running`.** The same call again picks up the job
  in progress, so a client that retries does not pay twice. One CV is generated at a time.

## Options considered

| Option | Why not |
| --- | --- |
| An approve tool that asks for confirmation | The model that would be reviewed is the one that relays the confirmation |
| Progress notifications to keep a long call alive | Reported as ignored by the desktop client, and the server cannot tell whether they worked |
| A separate tool to fetch the result of a job | One more tool for the model to choose wrong, when repeating the call says the same |
| Return the Markdown of the CV | It starts with the contact details |

## Consequences

- An application needs one step in the terminal between generating and recording.
- A job lives in the server process. If the client restarts the server mid-generation, the CV is
  lost and the calls already made are paid.
- The posting arrives through the chat model, which could shorten it. The tool asks for it word for
  word, and the analysis only keeps what that text says.
- Facts reach the client's conversation. The maintainer accepts this (spec, section 10).
