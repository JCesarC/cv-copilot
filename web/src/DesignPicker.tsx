import { useState } from "react";

import { DESIGNS, PALETTES, firstDesign, pdfPath, type Design, type Palette } from "./designs";
import type { Example } from "./examples";

export function DesignPicker({ example }: { example: Example }) {
  const [design, setDesign] = useState<Design>(() => firstDesign(example.profile));
  const [chosen, setChosen] = useState<Palette["id"] | null>(null);
  const palette = chosen ?? design.palette;
  const file = pdfPath(example.id, design.id, palette);
  const showsPdf = "pdfViewerEnabled" in navigator ? navigator.pdfViewerEnabled : true;
  return (
    <section aria-labelledby="cv" className="picker">
      <h2 id="cv">The CV</h2>
      <fieldset>
        <legend>Design</legend>
        {DESIGNS.map((item) => (
          <label key={item.id}>
            <input
              type="radio"
              name="design"
              value={item.id}
              checked={design.id === item.id}
              onChange={() => setDesign(item)}
            />
            <span>{item.name}</span>
            <small>
              {item.columns === 1
                ? "One column, for an ATS"
                : "Two columns, visual: an ATS can mix them"}
            </small>
          </label>
        ))}
      </fieldset>
      <p>An ATS is the program that many companies use to read CVs.</p>
      <fieldset>
        <legend>Color</legend>
        {PALETTES.map((item) => (
          <label key={item.id}>
            <input
              type="radio"
              name="palette"
              value={item.id}
              checked={palette === item.id}
              onChange={() => setChosen(item.id)}
            />
            <span
              className="swatch"
              style={{ background: `linear-gradient(135deg, ${item.color} 50%, ${item.side} 50%)` }}
            />
            <span>{item.name}</span>
          </label>
        ))}
      </fieldset>
      <p>
        <a href={file} target="_blank" rel="noreferrer">
          Open the CV (PDF)
        </a>{" "}
        <a href={file} download={`${example.id}-${design.id}-${palette}.pdf`}>
          Download it
        </a>
      </p>
      {showsPdf && (
        <>
          {/* A new key makes a new frame, so that a choice does not add a page to the history of the browser. */}
          <iframe
            key={file}
            src={`${file}#toolbar=0&navpanes=0&view=FitH`}
            title={`The CV in the ${design.name} design`}
            loading="lazy"
          />
        </>
      )}
    </section>
  );
}
