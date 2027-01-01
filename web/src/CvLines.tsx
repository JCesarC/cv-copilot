import type { Example, Fact, Line } from "./examples";

const SECTION_LABEL: Record<string, string> = {
  headline: "Headline",
  summary: "Summary",
  skills: "Skills",
  experience: "Experience",
  projects: "Projects",
  education: "Education",
  credentials: "Certifications and courses",
  languages: "Languages",
};

function runs<T>(items: readonly T[], keyOf: (item: T) => string): { key: string; items: T[] }[] {
  const groups: { key: string; items: T[] }[] = [];
  for (const item of items) {
    const key = keyOf(item);
    const last = groups[groups.length - 1];
    if (last !== undefined && last.key === key) {
      last.items.push(item);
    } else {
      groups.push({ key, items: [item] });
    }
  }
  return groups;
}

function firstFact(example: Example, line: Line): Fact | undefined {
  return example.facts.find((candidate) => candidate.id === line.fact_ids[0]);
}

function jobKey(example: Example, line: Line): string {
  const fact = firstFact(example, line);
  return JSON.stringify([
    fact?.title ?? null,
    fact?.organization ?? null,
    fact?.period ?? null,
  ]);
}

function jobHeading(fact: Fact | undefined): string {
  if (fact === undefined) {
    return "";
  }
  return [fact.title, fact.organization, fact.period]
    .filter((value) => value !== null)
    .join(", ");
}

function CvLine({ example, line }: { example: Example; line: Line }) {
  return (
    <details className="cv-line">
      <summary>{line.text}</summary>
      {line.text !== line.approved_text && (
        <p>A model shortened this line. The approved text is: {line.approved_text}</p>
      )}
      <ul>
        {line.fact_ids.map((id, index) => {
          const fact = example.facts.find((candidate) => candidate.id === id);
          if (fact === undefined) {
            return null;
          }
          const source = [fact.organization, fact.period]
            .filter((value) => value !== null)
            .join(", ");
          return (
            <li key={`${id}-${index}`}>
              {fact.summary}
              {source !== "" && (
                <>
                  {" "}
                  <span className="source">{source}</span>
                </>
              )}
            </li>
          );
        })}
      </ul>
    </details>
  );
}

export function CvLines({ example }: { example: Example }) {
  return (
    <section aria-labelledby="cv-lines">
      <h2 id="cv-lines">The CV, line by line</h2>
      <p>Open a line to see the facts behind it.</p>
      {runs(example.lines, (line) => line.section).map((group, groupIndex) => (
        <div key={`${groupIndex}-${group.key}`}>
          <h3>{SECTION_LABEL[group.key] ?? group.key}</h3>
          {group.key === "experience" || group.key === "projects" ? (
            runs(group.items, (line) => jobKey(example, line)).map((job, jobIndex) => {
              const first = job.items[0];
              const fact = first === undefined ? undefined : firstFact(example, first);
              return (
                <div key={`${jobIndex}-${job.key}`}>
                  <h4>{jobHeading(fact)}</h4>
                  {job.items.map((line, lineIndex) => (
                    <CvLine key={lineIndex} example={example} line={line} />
                  ))}
                </div>
              );
            })
          ) : (
            group.items.map((line, lineIndex) => (
              <CvLine key={lineIndex} example={example} line={line} />
            ))
          )}
        </div>
      ))}
    </section>
  );
}