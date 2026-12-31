import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

import { App } from "./App";

test("the home page names the project and says what it does", () => {
  const html = renderToStaticMarkup(<App path="/" />);

  expect(html).toContain("CV Copilot");
  expect(html).toContain("fact-grounded tailoring with evaluation");
  expect(html).not.toContain("Page not found");
});

test("any other path is not found and links to the home page", () => {
  const html = renderToStaticMarkup(<App path="/nothing" />);

  expect(html).toContain("Page not found");
  expect(html).toContain('<a href="/">');
});
