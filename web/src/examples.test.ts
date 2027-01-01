import { expect, test } from "vitest";

import { examples, parseExample } from "./examples";

test("every recorded example is loaded, in the order of its ID", () => {
  expect(examples.length).toBeGreaterThanOrEqual(2);
  const ids = examples.map((example) => example.id);
  expect(ids).toStrictEqual([...ids].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0)));
});

test("another version of the format is refused", () => {
  expect(() => parseExample({ schema_version: 2 })).toThrow("schema_version");
  expect(() => parseExample(null)).toThrow("schema_version");
});
