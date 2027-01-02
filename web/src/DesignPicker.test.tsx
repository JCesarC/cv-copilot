import { existsSync } from "node:fs";

import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

import { DesignPicker } from "./DesignPicker";
import { DESIGNS, PALETTES, firstDesign, pdfPath } from "./designs";
import { examples } from "./examples";

for (const example of examples) {
  test(`${example.id} shows the PDF of its first design`, () => {
    const html = renderToStaticMarkup(<DesignPicker example={example} />);
    const design = firstDesign(example.profile);
    const file = pdfPath(example.id, design.id, design.palette);
    expect(html.match(/type="radio"/g)).toHaveLength(11);
    expect(html.match(/checked=""/g)).toHaveLength(2);
    expect(html.split(`href="${file}"`).length - 1).toBe(2);
    expect(html).toContain(`src="${file}#toolbar=0&amp;navpanes=0&amp;view=FitH"`);
  });

  for (const design of DESIGNS) {
    for (const palette of PALETTES) {
      test(`${example.id} has the file for ${design.id} and ${palette.id}`, () => {
        const path = pdfPath(example.id, design.id, palette.id);
        expect(existsSync(new URL(`../public${path}`, import.meta.url))).toBe(true);
      });
    }
  }
}

test("firstDesign throws for a profile that has no design", () => {
  expect(() => firstDesign("nobody")).toThrow("no design for the profile nobody");
});
