import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

import { examples, type Example, type Line } from "./examples";
import { RejectedLines } from "./RejectedLines";

const NOTHING = "The checks rejected nothing in this run.";
const SHORTER = "The approved text was rejected too, so the shorter one stayed.";

/** The text as React writes it in the HTML. */
function escaped(text: string): string {
  return renderToStaticMarkup(<>{text}</>);
}

const LINE: Line = {
  section: "experience",
  text: "Designed an event pipeline.",
  approved_text: "Designed an event pipeline.",
  fact_ids: [],
  variant_ids: [],
  rejected: [],
};

/** The HTML of an example with only these lines. */
function render(lines: readonly Line[], dropped: readonly Line[] = []): string {
  const example = examples[0];
  if (example === undefined) {
    throw new Error("there are no examples");
  }
  return renderToStaticMarkup(<RejectedLines example={{ ...example, lines, dropped }} />);
}

const KAFKA = {
  text: "Designed an event pipeline on Kafka.",
  rejections: [
    { rule: "technologies", reason: "technologies that are not in the cited facts: Kafka" },
  ],
} as const;

test.each(examples.map((example): [string, Example] => [example.id, example]))(
  "%s shows every rejected text",
  (_id, example) => {
    const drafts = [...example.lines, ...example.dropped].flatMap((line) => line.rejected);
    const html = renderToStaticMarkup(<RejectedLines example={example} />);
    const pieces = html.split("<blockquote>").slice(1);
    expect(pieces).toHaveLength(drafts.length);
    drafts.forEach((draft, index) => {
      const piece = pieces[index];
      expect(piece?.startsWith(`${escaped(draft.text)}</blockquote>`)).toBe(true);
      for (const rejection of draft.rejections) {
        expect(piece?.includes(escaped(rejection.reason))).toBe(true);
      }
    });
    expect(html.includes(NOTHING)).toBe(drafts.length === 0);
  },
);

test("an accepted line shows what was rejected before", () => {
  const html = render([{ ...LINE, rejected: [KAFKA] }]);
  expect(html).toContain(KAFKA.text);
  expect(html).toContain("A technology that the facts do not show");
  expect(html).toContain(KAFKA.rejections[0].reason);
  expect(html).toContain("Another text was accepted: Designed an event pipeline.");
  expect(html).not.toContain(SHORTER);
});

test("a dropped line says that the CV goes without it", () => {
  const html = render([], [{ ...LINE, rejected: [KAFKA] }]);
  expect(html).toContain("the CV goes without this line");
  expect(html).not.toContain("Another text was accepted");
});

test("the approved text can be rejected too", () => {
  const html = render([
    {
      ...LINE,
      text: "Short.",
      approved_text: "Short and long.",
      rejected: [{ ...KAFKA, text: "Short and long." }],
    },
  ]);
  expect(html).toContain(SHORTER);
});

test("a run without rejections says so", () => {
  const html = render([LINE]);
  expect(html).toContain(NOTHING);
  expect(html).not.toContain("<blockquote>");
});
