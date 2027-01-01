const NAMES: Record<string, string> = {
  "senior-backend": "Senior backend engineer",
  "junior-full-stack": "Junior full stack developer",
  "ai-engineer": "AI engineer",
};

export function profileName(id: string): string {
  const name = NAMES[id];
  if (name === undefined) {
    throw new Error(`There is no name for the profile ${id}`);
  }
  return name;
}
