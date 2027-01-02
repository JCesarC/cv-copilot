import type { Example, Rejection, Requirement } from "./examples";

export type Step =
  | { kind: "posting"; title: string | null }
  | { kind: "requirement"; text: string }
  | { kind: "coverage"; text: string; status: Requirement["status"]; facts: number }
  | { kind: "rejected"; text: string; rejections: readonly Rejection[] }
  | { kind: "accepted"; text: string }
  | { kind: "dropped"; text: string }
  | { kind: "done"; lines: number; dropped: number };

/** The steps of the replay, in the order of the pipeline. */
export function stepsOf(example: Example): Step[] {
  const steps: Step[] = [{ kind: "posting", title: example.posting.title }];
  for (const requirement of example.requirements) {
    steps.push({ kind: "requirement", text: requirement.text });
  }
  for (const requirement of example.requirements) {
    steps.push({
      kind: "coverage",
      text: requirement.text,
      status: requirement.status,
      facts: requirement.fact_ids.length,
    });
  }
  for (const line of example.lines) {
    for (const rejected of line.rejected) {
      steps.push({
        kind: "rejected",
        text: rejected.text,
        rejections: rejected.rejections,
      });
    }
    steps.push({ kind: "accepted", text: line.text });
  }
  for (const line of example.dropped) {
    for (const rejected of line.rejected) {
      steps.push({
        kind: "rejected",
        text: rejected.text,
        rejections: rejected.rejections,
      });
    }
    steps.push({ kind: "dropped", text: line.text });
  }
  steps.push({
    kind: "done",
    lines: example.lines.length,
    dropped: example.dropped.length,
  });
  return steps;
}
