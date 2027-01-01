export type Status = "covered" | "partial" | "gap";

export type Requirement = {
  kind: "must" | "nice";
  text: string;
  technologies: readonly string[];
  status: Status;
  rationale: string;
  fact_ids: readonly string[];
};

export type Fact = {
  id: string;
  kind: string;
  summary: string;
  title: string | null;
  organization: string | null;
  period: string | null;
};

export type LineRule =
  | "fact_reference"
  | "numbers"
  | "technologies"
  | "identity"
  | "meaning"
  | "variant_reference"
  | "lost_details";

export type Rejection = {
  rule: LineRule;
  reason: string;
};

export type RejectedDraft = {
  text: string;
  rejections: readonly Rejection[];
};

export type Line = {
  section: string;
  text: string;
  approved_text: string;
  fact_ids: readonly string[];
  variant_ids: readonly string[];
  rejected: readonly RejectedDraft[];
};

export type Example = {
  schema_version: 1;
  id: string;
  profile: string;
  role: string;
  language: string;
  run: {
    recorded_at: string;
    commit: string;
    models: readonly string[];
    seconds: number;
  };
  posting: {
    title: string | null;
    company: string | null;
    text: string;
  };
  requirements: readonly Requirement[];
  lines: readonly Line[];
  dropped: readonly Line[];
  facts: readonly Fact[];
};

// The files are written by our own command and checked in Python, so the version is all that
// can differ here.
export function parseExample(value: unknown): Example {
  const version = (value as { schema_version?: unknown } | null)?.schema_version;
  if (version !== 1) {
    throw new Error(`An example needs schema_version 1, not ${String(version)}`);
  }
  return value as Example;
}

export const examples: readonly Example[] = Object.values(
  import.meta.glob("../content/examples/*.json", {
    eager: true,
    import: "default",
  }),
)
  .map((value) => parseExample(value))
  .sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
