import { Fragment, useEffect, useState } from "react";
import type { ReactNode } from "react";

import type { Example, Requirement } from "./examples";
import { RULE_WORDS } from "./rules";
import { stepsOf } from "./steps";
import type { Step } from "./steps";

const DURATION = 20_000;

type Part =
  | "Read the posting"
  | "Look for facts"
  | "Write and check each line"
  | "Result";

const PART: Record<Step["kind"], Part> = {
  posting: "Read the posting",
  requirement: "Read the posting",
  coverage: "Look for facts",
  rejected: "Write and check each line",
  accepted: "Write and check each line",
  dropped: "Write and check each line",
  done: "Result",
};

const PARTS: readonly Part[] = [
  "Read the posting",
  "Look for facts",
  "Write and check each line",
  "Result",
];

const STATUS_LABEL: Record<Requirement["status"], string> = {
  covered: "Covered",
  partial: "Partial",
  gap: "Gap",
};

function StepBody({ step }: { step: Step }) {
  switch (step.kind) {
    case "posting":
      return <>{step.title ?? "Untitled posting"}</>;
    case "requirement":
      return <>{step.text}</>;
    case "coverage":
      return (
        <>
          <strong className={`status ${step.status}`}>
            {STATUS_LABEL[step.status]}
          </strong>
          {` · ${step.text} (${step.facts} ${step.facts === 1 ? "fact" : "facts"})`}
        </>
      );
    case "rejected":
      return (
        <>
          <strong>Rejected:</strong> {step.text}
          {step.rejections.map((rejection, index) => (
            <p key={index}>{RULE_WORDS[rejection.rule]}.</p>
          ))}
        </>
      );
    case "accepted":
      return (
        <>
          <strong>Accepted:</strong> {step.text}
        </>
      );
    case "dropped":
      return (
        <>
          <strong>Left out:</strong> {step.text}
        </>
      );
    case "done":
      return <>{`${step.lines} lines accepted, ${step.dropped} left out`}</>;
  }
}

export function Simulation({
  example,
  replay,
  children,
}: {
  example: Example;
  replay: boolean;
  children: ReactNode;
}) {
  const steps = stepsOf(example);
  const total = steps.length;
  const [shown, setShown] = useState(replay ? 1 : total);
  const finished = shown >= total;
  useEffect(() => {
    if (finished) {
      return;
    }
    const timer = setTimeout(
      () => setShown((count) => count + 1),
      DURATION / total,
    );
    return () => clearTimeout(timer);
  }, [finished, shown, total]);
  const visible = steps.slice(0, shown);
  const last = visible[visible.length - 1];
  const current: Part =
    last === undefined ? "Read the posting" : PART[last.kind];
  return (
    <>
      <section aria-label="Replay" className="replay">
        <p>
          {`Replay of a recorded run. The real one took ${example.run.seconds} seconds and worked on ` +
            "all the lines together. Here they go one by one."}
        </p>
        <p aria-live="polite">
          <strong>{current}</strong>
        </p>
        {!finished && last !== undefined && (
          <div className="latest">
            <StepBody step={last} />
          </div>
        )}
        <button type="button" onClick={() => setShown(finished ? 1 : total)}>
          {finished ? "Play again" : "Skip to the result"}
        </button>
        <details open={!finished}>
          <summary>Steps of the run</summary>
          {PARTS.map((part, partIndex) => {
            const partSteps = visible.filter((step) => PART[step.kind] === part);
            if (partSteps.length === 0) {
              return null;
            }
            return (
              <Fragment key={partIndex}>
                <h2>{part}</h2>
                <ol>
                  {partSteps.map((step, index) => (
                    <li key={index} data-step={step.kind}>
                      <StepBody step={step} />
                    </li>
                  ))}
                </ol>
              </Fragment>
            );
          })}
        </details>
      </section>
      <section hidden={!finished}>{children}</section>
    </>
  );
}
