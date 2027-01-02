export const DESIGNS = [
  { id: "classic", name: "Classic", columns: 1, palette: "graphite" },
  { id: "banner", name: "Banner", columns: 1, palette: "teal" },
  { id: "playful", name: "Playful", columns: 1, palette: "cobalt" },
  { id: "sidebar", name: "Sidebar", columns: 2, palette: "emerald" },
  { id: "editorial", name: "Editorial", columns: 2, palette: "coral" },
] as const;

export const PALETTES = [
  { id: "graphite", name: "Graphite", color: "#333a44", side: "#cfd4db" },
  { id: "teal", name: "Teal", color: "#0f4c5c", side: "#bfd8dd" },
  { id: "cobalt", name: "Cobalt", color: "#1d4ed8", side: "#c7d7fb" },
  { id: "emerald", name: "Emerald", color: "#0b6b4f", side: "#bfe3d3" },
  { id: "coral", name: "Coral", color: "#b83a26", side: "#f9d0c5" },
  { id: "lime", name: "Lime", color: "#1f2420", side: "#c8f27a" },
] as const;

export type Design = (typeof DESIGNS)[number];
export type Palette = (typeof PALETTES)[number];

/** The design that the page of an example shows first, by profile. */
const FIRST: Record<string, Design["id"]> = { "senior-backend": "banner", "ai-engineer": "classic", "junior-full-stack": "playful" };

export function firstDesign(profile: string): Design {
  const found = DESIGNS.find((design) => design.id === FIRST[profile]);
  if (found === undefined) {
    throw new Error(`no design for the profile ${profile}`);
  }
  return found;
}

export function pdfPath(example: string, design: Design["id"], palette: Palette["id"]): string {
  return `/examples/${example}/${design}-${palette}.pdf`;
}
