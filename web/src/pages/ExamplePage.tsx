import { CvLines } from "../CvLines";
import { RejectedLines } from "../RejectedLines";
import { Simulation } from "../Simulation";
import type { Example, Fact, Requirement } from "../examples";

const STATUS_LABEL: Record<Requirement["status"], string> = {
  covered: "Covered",
  partial: "Partial",
  gap: "Gap",
};

const KIND_LABEL: Record<Requirement["kind"], string> = {
  must: "Required",
  nice: "Nice to have",
};

function RequirementItem({
  requirement,
  facts,
}: {
  requirement: Requirement;
  facts: readonly Fact[];
}) {
  const statusLabel = STATUS_LABEL[requirement.status];
  const kindLabel = KIND_LABEL[requirement.kind];
  const linked = requirement.fact_ids.flatMap((id) => {
    const fact = facts.find((candidate) => candidate.id === id);
    return fact === undefined ? [] : [fact];
  });
  return (
    <li>
      <h3>{requirement.text}</h3>
      <p>
        <strong className={`status ${requirement.status}`}>{statusLabel}</strong> · {kindLabel}
      </p>
      <p>{requirement.rationale}</p>
      {linked.length > 0 && (
        <ul>
          {linked.map((fact, index) => (
            <li key={`${fact.id}-${index}`}>{fact.summary}</li>
          ))}
        </ul>
      )}
    </li>
  );
}

export function ExamplePage({
  example,
  replay = true,
}: {
  example: Example;
  replay?: boolean;
}) {
  const date = new Date(example.run.recorded_at).toLocaleDateString("en-US", {
    dateStyle: "long",
    timeZone: "UTC",
  });
  const covered = example.requirements.filter((item) => item.status === "covered").length;
  const partial = example.requirements.filter((item) => item.status === "partial").length;
  const gap = example.requirements.filter((item) => item.status === "gap").length;
  return (
    <main>
      <p>
        <a href="/">CV Copilot</a>
      </p>
      <h1>{example.posting.title ?? "Untitled posting"}</h1>
      {example.posting.company !== null && <p>{example.posting.company}</p>}
      <p className="notice">
        This is a recorded run. It was made once on{" "}
        <time dateTime={example.run.recorded_at}>{date}</time>
        , with {example.run.models.join(" and ")}, and it is shown as it came out. The person
        and the companies are fictional.
      </p>
      <Simulation example={example} replay={replay}>
        <p>
          <a href={`/examples/${example.id}.pdf`} download>
            Download the CV (PDF)
          </a>
        </p>
        <details>
          <summary>Read the posting</summary>
          <p className="posting">{example.posting.text}</p>
        </details>
        <section aria-labelledby="coverage">
          <h2 id="coverage">Coverage</h2>
          <p>{`${covered} covered, ${partial} partial, ${gap} gap`}</p>
          {gap > covered && (
            <p>This posting has little to do with this profile, so it shows many gaps.</p>
          )}
          <ol className="requirements">
            {example.requirements.map((requirement, index) => (
              <RequirementItem
                key={index}
                requirement={requirement}
                facts={example.facts}
              />
            ))}
          </ol>
        </section>
        <CvLines example={example} />
        <RejectedLines example={example} />
      </Simulation>
    </main>
  );
}
