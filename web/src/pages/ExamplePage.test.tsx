import { existsSync } from "node:fs";

import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

import { App } from "../App";
import { firstDesign, pdfPath } from "../designs";
import { examples, type Example, type Status } from "../examples";
import { ExamplePage } from "./ExamplePage";

const LABELS: Record<Status, string> = { covered: "Covered", partial: "Partial", gap: "Gap" };
const FEW_MATCHES = "This posting has little to do with this profile";

/** The text as React writes it in the HTML. */
function escaped(text: string): string {
  return renderToStaticMarkup(<>{text}</>);
}

function first(): Example {
  const example = examples[0];
  if (example === undefined) {
    throw new Error("there are no examples");
  }
  return example;
}

/** An example with that many requirements of each status. */
function withCoverage(covered: number, partial: number, gap: number): Example {
  const statuses: Status[] = [
    ...Array<Status>(covered).fill("covered"),
    ...Array<Status>(partial).fill("partial"),
    ...Array<Status>(gap).fill("gap"),
  ];
  return {
    ...first(),
    requirements: statuses.map((status, index) => ({
      kind: "must",
      text: `Requirement ${index}`,
      technologies: [],
      status,
      rationale: "Because.",
      fact_ids: [],
    })),
  };
}

test.each(examples.map((example) => [example.id, example] as const))(
  "%s shows its recorded run",
  (id, example) => {
    const html = renderToStaticMarkup(<App path={`/examples/${id}`} />);
    expect(renderToStaticMarkup(<App path={`/examples/${id}/`} />)).toBe(html);

    const design = firstDesign(example.profile);
    const file = pdfPath(example.id, design.id, design.palette);
    expect(existsSync(new URL(`../../public${file}`, import.meta.url))).toBe(true);
    expect(html).toContain(`href="${file}"`);

    expect(html).toContain(`dateTime="${example.run.recorded_at}"`);
    const year = new Date(example.run.recorded_at).getUTCFullYear().toString();
    expect(html).toContain(`, ${year}</time>`);
    for (const model of example.run.models) {
      expect(html).toContain(model);
    }

    const coverage = html.split("id=\"cv-lines\"")[0] ?? "";
    const pieces = coverage.split("<h3>").slice(1);
    expect(pieces).toHaveLength(example.requirements.length);
    example.requirements.forEach((requirement, index) => {
      const piece = pieces[index] ?? "";
      expect(piece.startsWith(`${escaped(requirement.text)}</h3>`)).toBe(true);
      expect(piece).toContain(`>${LABELS[requirement.status]}</strong>`);
      expect(piece).toContain(escaped(requirement.rationale));
    });

    const numbers =
      /(\d+) covered, (\d+) partial, (\d+) gap/.exec(html)?.slice(1).map(Number) ?? [];
    expect(numbers).toEqual([
      example.requirements.filter((item) => item.status === "covered").length,
      example.requirements.filter((item) => item.status === "partial").length,
      example.requirements.filter((item) => item.status === "gap").length,
    ]);
  },
);

test("a posting with more gaps than matches says so", () => {
  expect(renderToStaticMarkup(<ExamplePage example={withCoverage(1, 0, 6)} />)).toContain(
    FEW_MATCHES,
  );
  expect(renderToStaticMarkup(<ExamplePage example={withCoverage(4, 0, 3)} />)).not.toContain(
    FEW_MATCHES,
  );
});

test("the text of a posting is never HTML", () => {
  const html = renderToStaticMarkup(
    <ExamplePage
      example={{
        ...first(),
        posting: { title: null, company: null, text: "<b>x</b>" },
      }}
    />,
  );
  expect(html).toContain("&lt;b&gt;x&lt;/b&gt;");
  expect(html).not.toContain("<b>x</b>");
  expect(html).toContain("Untitled posting");
});

test("an example that does not exist is not found", () => {
  expect(renderToStaticMarkup(<App path="/examples/nothing" />)).toContain("Page not found");
});
