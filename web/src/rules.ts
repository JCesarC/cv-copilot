import type { LineRule } from "./examples";

export const RULE_WORDS: Record<LineRule, string> = {
  fact_reference: "No verified fact behind it",
  numbers: "A number that the facts do not show",
  technologies: "A technology that the facts do not show",
  identity: "A name, title or date that does not match",
  meaning: "The judge found a change of meaning",
  variant_reference: "Words that were not approved",
  lost_details: "A number or technology was lost",
};
