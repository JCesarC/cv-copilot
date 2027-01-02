import type { Example, Line, RejectedDraft } from "./examples";
import { RULE_WORDS } from "./rules";

type RejectedItem = {
  draft: RejectedDraft;
  line: Line;
  hasAlternative: boolean;
};

function collectRejected(example: Example): RejectedItem[] {
  return [
    ...example.lines.flatMap((line) =>
      line.rejected.map((draft) => ({ draft, line, hasAlternative: true })),
    ),
    ...example.dropped.flatMap((line) =>
      line.rejected.map((draft) => ({ draft, line, hasAlternative: false })),
    ),
  ];
}

export function RejectedLines({ example }: { example: Example }) {
  const items = collectRejected(example);
  return (
    <section aria-labelledby="rejected">
      <h2 id="rejected">What the checks rejected</h2>
      {items.length === 0 ? (
        <p>The checks rejected nothing in this run.</p>
      ) : (
        <>
          <p>
            Before a line reaches the CV, rules in code and a second model compare it with the
            facts. These texts did not pass.
          </p>
          <ul className="rejected">
            {items.map(({ draft, line, hasAlternative }, index) => (
              <li key={index}>
                <blockquote>{draft.text}</blockquote>
                {draft.rejections.map((rejection, rejectionIndex) => (
                  <p key={rejectionIndex}>
                    <strong>{RULE_WORDS[rejection.rule]}.</strong> {rejection.reason}
                  </p>
                ))}
                {hasAlternative ? (
                  <>
                    <p>Another text was accepted: {line.text}</p>
                    {draft.text === line.approved_text &&
                      line.text !== line.approved_text && (
                        <p>The approved text was rejected too, so the shorter one stayed.</p>
                      )}
                  </>
                ) : (
                  <p>No other text was accepted, so the CV goes without this line.</p>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
