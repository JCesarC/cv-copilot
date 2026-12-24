# Model cost and quality

What each Claude model cost and how well it did on each step of the pipeline, as of 2026-12-24.
Every number is either **measured** (printed by a run) or marked as an **estimate**. The decision
that follows from them is [ADR 0011](adr/0011-use-the-smallest-model-that-passes.md).

All runs used the fictional profile and postings of the evals. The samples are small (5 postings,
30 judge lines, 7 CVs), so a few points of difference are not evidence that one model is better.

## Actual spend

What the Anthropic Console showed for the API key of the project, from 1 December to 2026-12-24 at
06:57 UTC (**measured**). It covers development: runs of the evals and the maintainer's own use.

| Model | Input tokens | Output tokens | Cost |
| --- | --- | --- | --- |
| Claude Opus 5.6 | 1,196,977 | 202,117 | US$8.83 |

About US$0.41 of it was spent on 23 December and the rest on 24 December, most of it by runs of the
evals that CI started on every push. The same tokens at the prices below give US$8.83 too, so the
price list that the ledger uses matches the bill.

Three changes followed, on the same day:

1. Each step moved to the cheapest model that passes its evals
   ([ADR 0011](adr/0011-use-the-smallest-model-that-passes.md)).
2. The evals stopped running on every push and now run by hand
   ([ADR 0012](adr/0012-run-the-evals-by-hand.md)).
3. Every call is now recorded (see [Keeping the record](#keeping-the-record)).

Their effect on the bill is not measured yet.

## Price per million tokens

| Model | Input | Output |
| --- | --- | --- |
| Claude Opus 5.6 | US$4.00 | US$20.00 |
| Claude Sonnet 5.6 | US$2.00 | US$10.00 |
| Claude Haiku 5.5, prompts up to 100K tokens | US$0.10 | US$0.50 |

Source: [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing), checked on
2026-12-24. Thinking is billed as output.

## Quality of each step

| Step | Opus 5.6 | Sonnet 5.6 | Haiku 5.5 | In use |
| --- | --- | --- | --- | --- |
| Posting analysis: requirements F1 | 1.00 | not measured | 1.00 | Haiku |
| Posting analysis: posting details F1 | 1.00 | not measured | 0.90 to 0.95 | Haiku |
| Coverage: labeled project requirements | 0.83 to 1.00 | 1.00 | 0.83 | Sonnet |
| Coverage: accuracy over whole CVs | 0.95 to 0.98 | 0.94 to 0.98 | 0.85, one overstated | Sonnet |
| Judge: agreement on labeled lines | 1.00 | 1.00 | 0.97 to 1.00 | Sonnet |
| Drafting: unsupported claims in the final CVs | 0 | not measured | 0 | Haiku |

- Haiku agreed with most judge labels, but inside whole CVs it accepted two shortened lines that
  changed a fact, and once gave no clear verdict. That is why the judge runs on Sonnet.
- Drafting has no score of its own. It only runs when a text has to be shortened, and the rules and
  the judge check what it writes.
- The Haiku drafting result comes from the run whose judge was Sonnet.

## Cost

Measured runs of `python -m evals` (all on 2026-12-24):

| Models | Calls | Input | Output | Cost | Passed |
| --- | --- | --- | --- | --- | --- |
| Haiku on every step | 42 | 118,887 | 48,048 | US$0.036 | No |
| Haiku, Sonnet for coverage | 41 | 118,959 | 43,400 | US$0.164 | No |
| Haiku, Sonnet for coverage and judge | 44 | 124,020 | 31,341 | US$0.458 | Yes |

Estimates for one run of the evals with one model on every step, with the tokens of the last run
(124,020 input, 31,341 output). Another model writes another number of tokens, so read them as an
order of magnitude:

| Model on every step | Estimate |
| --- | --- |
| Opus 5.6 | US$1.12 |
| Sonnet 5.6 | US$0.56 |
| Haiku 5.5 | US$0.03 (measured: US$0.036) |

The runs with Opus did not report tokens, so the cost of one was never measured. The US$1.12 is
probably too high: the total above does not leave room for that much in each of the Opus runs of
that day, which suggests that Opus writes fewer tokens than Haiku and Sonnet. Do not quote a saving
against Opus from it.

One CV costs about US$0.05 with the models in use (**estimate**: the US$0.39 of the whole-CV part of
the last run, over 7 fictional CVs). A real profile has more facts than the fictional one.

## Keeping the record

Every model call of the CLI and of a local run of the evals is appended to `private/spend.jsonl`:
date, command, model, tokens and cost. `uv run copilot spend` adds them up. The file stays on the
machine that made the calls. A run of the Evals workflow prints its cost in its log, and the
Anthropic Console has the total of each API key.
