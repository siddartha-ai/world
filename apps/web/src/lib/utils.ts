import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/*
 * tailwind-merge must know the custom type-role and font-size utilities,
 * otherwise it treats `type-label` and `text-severity-minor` as conflicting
 * classes and drops one of them.
 */
const twMerge = extendTailwindMerge<"type-role">({
  extend: {
    classGroups: {
      "font-size": [{ text: ["2xs"] }],
      "type-role": [
        "type-display",
        "type-heading",
        "type-title",
        "type-body",
        "type-small",
        "type-label",
        "type-data",
      ],
    },
  },
});

/** Joins class names and resolves Tailwind conflicts (later classes win). */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
