// A building in the guided setup, as the list of buildings in progress gives it (api/setup.py index), and how far it
// got in a few words: copies of one example look alike without it (ux-review F4). Shared by Add a building and
// Projects, so it lives apart from either page's code.
export type InProgress = {
  slug: string; name: string; updated: number; created: number; example: string | null;
  steps_read: number; steps_total: number; located: boolean; published: string | null;
  /** documents per step (only steps that have some) */
  files?: Record<string, number>;
};

export const progress = (b: InProgress) => [
  b.published ? "published" : `${b.steps_read} of ${b.steps_total} documents read`,
  b.located ? "on the map" : null,
].filter(Boolean).join(" · ");
