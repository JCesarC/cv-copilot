import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { examples } from "./examples";
import { RULE_WORDS } from "./rules";
import { Simulation } from "./Simulation";
import { stepsOf } from "./steps";

function countSteps(html: string): number {
  return html.split("data-step=").length - 1;
}

describe("Simulation", () => {
  it.each(examples.map((example) => [example.id, example] as const))(
    "%s",
    (_id, example) => {
      const children = <p>The result</p>;
      const replaying = renderToStaticMarkup(
        <Simulation example={example} replay>
          {children}
        </Simulation>,
      );
      expect(countSteps(replaying)).toBe(1);
      expect(replaying).toContain("Skip to the result");
      expect(replaying).toContain(
        '<section hidden=""><p>The result</p></section>',
      );
      expect(replaying).not.toContain("Play again");
      expect(replaying).toContain(
        `The real one took ${example.run.seconds} seconds`,
      );

      const whole = renderToStaticMarkup(
        <Simulation example={example} replay={false}>
          {children}
        </Simulation>,
      );
      expect(countSteps(whole)).toBe(stepsOf(example).length);
      expect(whole).toContain("Play again");
      expect(whole).toContain("<section><p>The result</p></section>");
      expect(whole).not.toContain('hidden=""');
      expect(whole).toContain(
        `The real one took ${example.run.seconds} seconds`,
      );
    },
  );

  it("shows the rule words of every rejection", () => {
    for (const example of examples) {
      const html = renderToStaticMarkup(
        <Simulation example={example} replay={false}>
          <p>The result</p>
        </Simulation>,
      );
      const drafts = [...example.lines, ...example.dropped].flatMap(
        (line) => line.rejected,
      );
      for (const draft of drafts) {
        for (const rejection of draft.rejections) {
          expect(html).toContain(RULE_WORDS[rejection.rule]);
        }
      }
    }
  });
});

it("the last step is next to the button only while it runs", () => {
  const example = examples[0];
  if (example === undefined) {
    throw new Error("there are no examples");
  }
  const render = (replay: boolean) =>
    renderToStaticMarkup(
      <Simulation example={example} replay={replay}>
        <p>The result</p>
      </Simulation>,
    );
  expect(render(true)).toContain(`<div class="latest">${example.posting.title}</div><button`);
  expect(render(false)).not.toContain('class="latest"');
});
