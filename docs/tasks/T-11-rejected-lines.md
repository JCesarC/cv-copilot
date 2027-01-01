# T-11: Show what the checks rejected

Branch: `feat/m3-rejected-lines`
Needs: T-10 merged, and the result of T-07 accepted by the owner
Covers: M3, "the rejected lines". Section 8, "the lines that were rejected and why"

## Goal

The visitor sees each text that the checks rejected, the rule that it broke and the reason.

## Read first

- `web/src/CvLines.tsx`, its test and `web/src/examples.ts`
- `src/copilot/domain.py`: `LineRule`
- `docs/spec.md`, section 7
- `docs/adr/0026-the-open-demo-replays-recorded-runs.md`

## Change

- `web/src/RejectedLines.tsx`, with `{ example }: { example: Example }`: every entry of `rejected`, in `lines` and in `dropped`, with the rejected text, each rule in words with its reason, and if the line was accepted later or left out. The words are a `Record<LineRule, string>`, so that a rule without them fails the type check:

  | Rule | Words |
  | --- | --- |
  | `fact_reference` | No verified fact behind it |
  | `numbers` | A number that the facts do not show |
  | `technologies` | A technology that the facts do not show |
  | `identity` | A name, title or date that does not match |
  | `meaning` | The judge found a change of meaning |
  | `variant_reference` | Words that were not approved |
  | `lost_details` | A number or technology was lost |

- When the rejected text is the approved one of a line that was shortened, it adds: "The approved text was rejected too, so the shorter one stayed."
- Without any: "The checks rejected nothing in this run."
- `web/src/pages/ExamplePage.tsx`: it shows them after the lines of the CV.
- `web/src/RejectedLines.test.tsx`: the cases below.

## New dependencies

None.

## Done when

- [x] For each JSON there are as many rejected texts as entries of `rejected` in `lines` and in `dropped`, all together
- [x] A line accepted after "Designed an event pipeline on Kafka." was rejected with the rule `technologies` and the reason "technologies that are not in the cited facts: Kafka" shows that text, "A technology that the facts do not show", the reason, and that another text was accepted
- [x] An accepted line "Short." whose `approved_text` is "Short and long.", with that text in `rejected`, shows the sentence of the approved text
- [x] An example with every `rejected` and `dropped` empty shows "The checks rejected nothing in this run."
- [x] The full check passes

## Not in this task

Changing the JSON, or writing an example of a rejection by hand: the spec does not allow it.

## For the owner

Before: accept the result of T-07, or decide what to show if nothing was rejected.
After: compare the rejected texts of one example with its JSON.

## Report (executor)

- `web/src/RejectedLines.tsx` (new) shows every rejected text with its rule, its reason and what happened to the line. `LineRule` is a type now, so a rule without words fails the type check.
- The owner accepted the recordings of T-07 on 2027-01-01. Three of the six examples have rejected texts, and the others say that nothing was rejected.
- Full check with the database: lint, formatting, types and the four commands of the site pass; 809 tests passed and 23 were skipped, which need the real embedding model. The site has 49 tests.
- The coordinator looked at the section of `senior-backend--ai-engineer` on a screen of a computer.
- The local model wrote the code and the tests, in two short tasks. Another session of it reviewed them and found no defects.
