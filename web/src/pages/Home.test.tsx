import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

import { App } from "../App";
import { examples, type Status } from "../examples";
import { profileName } from "../profiles";

const home = renderToStaticMarkup(<App path="/" />);

/** The text as React writes it in the HTML. */
function escaped(text: string): string {
  return renderToStaticMarkup(<>{text}</>);
}

test("there is exactly one link to each example", () => {
  const links = [...home.matchAll(/href="\/examples\/([^"]+)"/g)].map((match) => match[1]);
  const ids = examples.map((example) => example.id);
  expect(links.sort()).toEqual(ids.sort());
});

test.each(examples.map((example) => [example.id, example] as const))(
  "the card of %s shows its posting and its coverage",
  (id, example) => {
    const start = home.indexOf(`href="/examples/${id}"`);
    const card = home.slice(start, home.indexOf("</li>", start));

    const count = (status: Status) =>
      example.requirements.filter((requirement) => requirement.status === status).length;

    const counts = [
      `${count("covered")} covered`,
      `${count("partial")} partial`,
      `${count("gap")} gap`,
    ].join(", ");
    expect(card).toContain(counts);
    expect(card).toContain(escaped(example.posting.title ?? "Untitled posting"));
    if (example.posting.company !== null) {
      expect(card).toContain(escaped(example.posting.company));
    }
  },
);

test("every example is under the name of its profile", () => {
  for (const example of examples) {
    const before = home.slice(0, home.indexOf(`href="/examples/${example.id}"`));
    const headings = [...before.matchAll(/<h3>(.*?)<\/h3>/g)];
    expect(headings.at(-1)?.[1]).toBe(profileName(example.profile));
  }
});

test("a profile without a name is an error", () => {
  expect(() => profileName("other")).toThrow("other");
});

test.each(["/", ...examples.map((example) => `/examples/${example.id}`)])(
  "%s asks for nothing",
  (path) => {
    const html = renderToStaticMarkup(<App path={path} />);
    const asks = html.replace(/<input type="radio"[^>]*>/g, "");
    expect(asks).not.toMatch(/<(form|input|textarea)/);
  },
);

test("it does not promise what is not built", () => {
  expect(home).not.toMatch(/\bAWS\b|Amazon|paste|sign in|account/i);
  expect(home).toContain("Nothing you do here is sent or stored.");
});
