import { Fragment } from "react";

import { examples, type Example } from "../examples";
import { profileName } from "../profiles";

function summary(example: Example): string {
  let covered = 0;
  let partial = 0;
  let gap = 0;
  for (const requirement of example.requirements) {
    if (requirement.status === "covered") {
      covered += 1;
    } else if (requirement.status === "partial") {
      partial += 1;
    } else {
      gap += 1;
    }
  }
  return `${covered} covered, ${partial} partial, ${gap} gap`;
}

export function Home() {
  const profiles: string[] = [];
  for (const example of examples) {
    if (!profiles.includes(example.profile)) {
      profiles.push(example.profile);
    }
  }

  return (
    <main>
      <h1>CV Copilot</h1>
      <p>
        CV Copilot is fact-grounded tailoring with evaluation, not a CV generator and not a
        mass-application tool.
      </p>
      <p>
        It adapts a CV to a job posting, and every line can be traced back to the verified facts
        of the person.
      </p>
      <p>
        <a href="#examples">See the recorded examples</a>
      </p>

      <section aria-labelledby="how">
        <h2 id="how">How it works</h2>
        <ol>
          <li>
            <strong>Read the posting.</strong> It lists each requirement, and whether it is
            required or nice to have.
          </li>
          <li>
            <strong>Find the facts.</strong> It looks for the verified facts that cover each
            requirement, and says which ones are gaps.
          </li>
          <li>
            <strong>Write and check each line.</strong> Rules in code and a second model compare
            each line with its facts. A line that says more is rejected.
          </li>
          <li>
            <strong>A person approves.</strong> The CV is a draft until the person reads it and
            approves it.
          </li>
        </ol>
      </section>

      <section aria-labelledby="never">
        <h2 id="never">What it never does</h2>
        <ul>
          <li>It never invents a claim. What the facts do not show is a gap.</li>
          <li>It never applies to a job by itself.</li>
          <li>It never changes the texts that the person approved without showing it.</li>
        </ul>
      </section>

      <section aria-labelledby="examples">
        <h2 id="examples">Recorded examples</h2>
        <p>
          These are recorded runs of fictional people. Nothing you do here is sent or stored.
        </p>
        {profiles.map((profile) => (
          <Fragment key={profile}>
            <h3>{profileName(profile)}</h3>
            <ul className="cards">
              {examples
                .filter((example) => example.profile === profile)
                .map((example) => (
                  <li key={example.id}>
                    <a href={`/examples/${example.id}`}>
                      {example.posting.title ?? "Untitled posting"}
                    </a>
                    {example.posting.company !== null ? <p>{example.posting.company}</p> : null}
                    <p>{summary(example)}</p>
                  </li>
                ))}
            </ul>
          </Fragment>
        ))}
      </section>

      <p>
        <a href="https://github.com/JCesarC/cv-copilot">Read the code on GitHub</a>
      </p>
    </main>
  );
}
