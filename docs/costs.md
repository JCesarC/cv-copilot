# Model cost and quality

What each Claude model cost and how well it did on each step of the pipeline, as of 2026-12-24.
Every number is either **measured** (printed by a run) or marked as an **estimate**. The decision
that follow from them are [ADR 0011](adr/0011-use-the-smallest-model-that-passes.md) and
[ADR 0015](adr/0015-an-economy-mode-for-the-review-steps.md).

## The short version

One run of the evals, on the same cases (**measured**, one run each):

| Models | Cost | Against Opus | Coverage accuracy | Posting details F1 |
| --- | --- | --- | --- | --- |
| Claude Opus 5.6 on every step | US$0.731 | | 0.96 | 1.00 |
| Quality mode: Haiku, Sonnet to review | US$0.458 | 37% cheaper | 0.94 | 0.90 |
| Economy mode: Haiku on every step | US$0.077 | 90% cheaper | 0.96 | 0.95 |

All three had no unsupported claims. Economy mode got rules of its own after two failures on these
cases, so its result is the most favorable to it.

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

| Step | Opus 5.6 | Sonnet 5.6 | Haiku 5.5 | Haiku 5.5, economy rules |
| --- | --- | --- | --- | --- |
| Posting analysis: requirements F1 | 1.00 | not measured | 0.99 to 1.00 | same prompt |
| Posting analysis: posting details F1 | 1.00 | not measured | 0.90 to 0.95 | same prompt |
| Coverage: labeled project requirements | 0.83 to 1.00 | 1.00 | 0.83 | 1.00 |
| Coverage: accuracy over whole CVs | 0.95 to 0.98 | 0.94 to 0.98 | 0.85, one overstated | 0.90 to 0.96 |
| Judge: agreement on labeled lines | 1.00 | 1.00 | 0.97 to 1.00 | 1.00 |
| Drafting: unsupported claims in the final CVs | 0 | not measured | 0 | 0 to 1 |

- Without rules of its own, Haiku agreed with most judge labels, but inside whole CVs it accepted two
  shortened lines that changed a fact, and once gave no clear verdict.
- The first run with the economy rules failed: one unsupported claim, and a posting value that was
  not there. It also dropped a true line, so one rule was reworded.
- Drafting has no score of its own. It only runs when a text has to be shortened, and the rules and
  the judge check what it writes.

## Cost

Measured runs of `python -m evals` (all on 2026-12-24):

| Models | Calls | Input | Output | Cost | Passed |
| --- | --- | --- | --- | --- | --- |
| Opus on every step | 27 | 99,762 | 16,587 | US$0.731 | Yes |
| Haiku on every step | 42 | 118,887 | 48,048 | US$0.036 | No |
| Haiku, Sonnet for coverage | 41 | 118,959 | 43,400 | US$0.164 | No |
| Haiku, Sonnet for coverage and judge | 44 | 124,020 | 31,341 | US$0.458 | Yes |
| Economy rules, first version | 42 | 123,512 | 67,429 | US$0.083 | No |
| Economy mode | 41 | 122,671 | 67,605 | US$0.077 | Yes |

The smaller models make more calls, because more of their drafts are rejected and tried again, and
Haiku writes more tokens than Opus. That is why quality mode saves much less than the prices per
token suggest.

One CV costs about US$0.05 in quality mode and US$0.01 in economy mode (**estimates**: the whole-CV
part of the runs above, over 7 fictional CVs). A real profile has more facts than the fictional one.

## Recorded examples

What the examples of the public demo cost (**measured** on 2027-01-01, one run each, in quality
mode). The cost includes the second check of the lines that changed. The seconds do not.

| Example | Calls | Input | Output | Cost | Seconds | Pages | Rejected texts | Dropped lines |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `senior-backend--backend-engineer` | 6 | 16,706 | 4,338 | US$0.057 | 25 | 1 | 1 | 0 |
| `ai-engineer--ai-engineer` | 8 | 28,490 | 9,571 | US$0.090 | 48 | 2 | 2 | 0 |
| `senior-backend--ai-engineer` | 6 | 16,171 | 4,409 | US$0.058 | 27 | 1 | 2 | 1 |
| `junior-full-stack--full-stack-engineer` | 3 | 9,239 | 2,471 | US$0.030 | 22 | 1 | 0 | 0 |
| `junior-full-stack--data-engineer.es` | 3 | 9,734 | 1,978 | US$0.028 | 15 | 1 | 0 | 0 |
| `ai-engineer--full-stack-engineer` | 5 | 20,129 | 6,554 | US$0.061 | 35 | 2 | 0 | 0 |

The last one is a second run: the first cost US$0.068 and dropped the summary, because the text in
the profile said more than its facts. That text was corrected and the first run was discarded.

The evals ran once before them and passed: 44 calls, US$0.475, coverage accuracy 0.96 and no
unsupported claims. All together cost US$0.87.

## Keeping the record

Every model call of the CLI and of a local run of the evals is appended to `private/spend.jsonl`:
date, command, model, tokens and cost. `uv run copilot spend` adds them up. The file stays on the
machine that made the calls. A run of the Evals workflow prints its cost in its log, and the
Anthropic Console has the total of each API key.
