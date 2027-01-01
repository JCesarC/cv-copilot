import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

import { CvLines } from "./CvLines";
import { examples, type Example, type Line } from "./examples";

/** The text as React writes it in the HTML. */
function escaped(text: string): string {
  return renderToStaticMarkup(<>{text}</>);
}

function byId(id: string): Example {
  const example = examples.find((item) => item.id === id);
  if (example === undefined) {
    throw new Error(`there is no example ${id}`);
  }
  return example;
}

/** The HTML of an example with only one line, changed as asked. */
function withLine(change: Partial<Line>): string {
  const example = byId("senior-backend--backend-engineer");
  const line = example.lines.find((item) => item.section === "experience");
  if (line === undefined) {
    throw new Error("there is no line of experience");
  }
  return renderToStaticMarkup(
    <CvLines example={{ ...example, lines: [{ ...line, ...change }] }} />,
  );
}

test.each(examples.map((example) => [example.id, example] as const))(
  "%s opens every line to its facts",
  (_id, example) => {
    const html = renderToStaticMarkup(<CvLines example={example} />);
    const pieces = html.split("<details").slice(1);
    expect(pieces).toHaveLength(example.lines.length);
    example.lines.forEach((line, index) => {
      const piece = pieces[index];
      expect(piece).toContain(`<summary>${escaped(line.text)}</summary>`);
      for (const factId of line.fact_ids) {
        const fact = example.facts.find((item) => item.id === factId);
        expect(fact).toBeDefined();
        if (fact === undefined) {
          throw new Error(`there is no fact ${factId}`);
        }
        expect(piece).toContain(escaped(fact.summary));
      }
    });
  },
);

test("the experience is under its jobs, in the order of the PDF", () => {
  const example = byId("senior-backend--backend-engineer");
  const html = renderToStaticMarkup(<CvLines example={example} />);
  const start = html.indexOf("<h3>Experience</h3>");
  const end = html.indexOf("<h3>Projects</h3>");
  const part = html.slice(start, end);
  const headings = [...part.matchAll(/<h4>(.*?)<\/h4>/g)].map((match) => match[1]);
  expect(headings).toHaveLength(2);
  expect(headings[0]).toContain("Senior Backend Engineer");
  expect(headings[0]).toContain("Acme Robotics");
  expect(headings[1]).toContain("Backend Developer");
  expect(headings[1]).toContain("Example Logistics");
});

test("a shortened line shows its approved text", () => {
  const html = withLine({ text: "Short.", approved_text: "Short and long." });
  expect(html).toContain("<summary>Short.</summary>");
  expect(html).toContain("Short and long.");
  expect(html).toContain("A model shortened this line");
});

test("a line that did not change shows its text once", () => {
  const html = withLine({
    text: "The same line.",
    approved_text: "The same line.",
  });
  expect(html.split("The same line.")).toHaveLength(2);
  expect(html).not.toContain("A model shortened this line");
});