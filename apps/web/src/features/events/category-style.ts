/*
 * How event categories look wherever they are drawn (globe markers, legends,
 * badges). Colors are chart slots (docs/frontend/design-system.md §5): fixed
 * per category so filtering never repaints the rest, never cycled. The
 * taxonomy has ten categories and the palette eight slots, so the seven most
 * common categories get their own slot and the rest share "Other" (slot 8).
 */

export type ChartSlot = 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8;

const SLOTS: Readonly<Record<string, ChartSlot>> = {
  geopolitics: 1,
  "natural-disaster": 2,
  weather: 3,
  cybersecurity: 4,
  finance: 5,
  energy: 6,
  maritime: 7,
};

export const OTHER_SLOT: ChartSlot = 8;

export function categorySlot(slug: string): ChartSlot {
  return SLOTS[slug] ?? OTHER_SLOT;
}

/** The CSS custom property holding the category's color, e.g. "--chart-2". */
export function categoryColorVar(slug: string): `--chart-${ChartSlot}` {
  return `--chart-${String(categorySlot(slug))}` as `--chart-${ChartSlot}`;
}

// Literal class names so Tailwind generates them.
const DOT_CLASSES: Record<ChartSlot, string> = {
  1: "bg-chart-1",
  2: "bg-chart-2",
  3: "bg-chart-3",
  4: "bg-chart-4",
  5: "bg-chart-5",
  6: "bg-chart-6",
  7: "bg-chart-7",
  8: "bg-chart-8",
};

/** Background utility for a category's legend dot. */
export function categoryDotClass(slug: string): string {
  return DOT_CLASSES[categorySlot(slug)];
}
