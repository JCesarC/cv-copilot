import { expect, test } from "vitest";
import type { Example } from "./examples";
import { examples } from "./examples";
import { stepsOf } from "./steps";

test("a run gives its steps in order", () => {
  const first = examples[0];
  if (first === undefined) {
    throw new Error("no example to test");
  }
  const run: Example = {
    ...first,
    requirements: [
      {
        kind: "must",
        text: "five years of Python",
        technologies: [],
        status: "covered",
        rationale: "",
        fact_ids: ["f1", "f2"],
      },
      {
        kind: "nice",
        text: "remote",
        technologies: [],
        status: "gap",
        rationale: "",
        fact_ids: [],
      },
    ],
    lines: [
      {
        section: "summary",
        text: "one",
        approved_text: "",
        fact_ids: [],
        variant_ids: [],
        rejected: [
          {
            text: "draft",
            rejections: [{ rule: "numbers", reason: "invented" }],
          },
        ],
      },
      {
        section: "summary",
        text: "two",
        approved_text: "",
        fact_ids: [],
        variant_ids: [],
        rejected: [],
      },
    ],
    dropped: [
      {
        section: "summary",
        text: "gone",
        approved_text: "",
        fact_ids: [],
        variant_ids: [],
        rejected: [
          { text: "a", rejections: [{ rule: "numbers", reason: "r" }] },
          { text: "b", rejections: [{ rule: "identity", reason: "r" }] },
          { text: "c", rejections: [{ rule: "meaning", reason: "r" }] },
        ],
      },
    ],
  };
  const steps = stepsOf(run);
  expect(steps.map((step) => step.kind)).toEqual([
    "posting",
    "requirement",
    "requirement",
    "coverage",
    "coverage",
    "rejected",
    "accepted",
    "accepted",
    "rejected",
    "rejected",
    "rejected",
    "dropped",
    "done",
  ]);
  expect(steps[3]).toEqual({
    kind: "coverage",
    text: "five years of Python",
    status: "covered",
    facts: 2,
  });
  expect(steps[steps.length - 1]).toEqual({
    kind: "done",
    lines: 2,
    dropped: 1,
  });
});

test.each(examples)("steps of $id", (example: Example) => {
  const rejected = [...example.lines, ...example.dropped].reduce(
    (total, line) => total + line.rejected.length,
    0,
  );
  expect(stepsOf(example)).toHaveLength(
    2 +
      2 * example.requirements.length +
      example.lines.length +
      example.dropped.length +
      rejected,
  );
});
