import type { LucideIcon } from "lucide-react";

/** A top-level section of the application, as shown in navigation. */
export type SectionStatus = "available" | "coming-soon";
export type SectionGroup = "monitor" | "domains" | "analysis" | "platform";

export interface Section {
  id: string;
  path: string;
  label: string;
  icon: LucideIcon;
  group: SectionGroup;
  status: SectionStatus;
  /** One sentence on what the section shows (or will show). */
  summary: string;
  /** For coming-soon sections: where the work sits in docs/roadmap.md. */
  roadmap?: string;
}

export const SECTION_GROUP_LABELS: Record<SectionGroup, string> = {
  monitor: "Monitor",
  domains: "Domains",
  analysis: "Analysis",
  platform: "Platform",
};

/** The section whose path matches `pathname` (the longest matching prefix). */
export function sectionForPath(
  sections: readonly Section[],
  pathname: string,
): Section | undefined {
  return [...sections]
    .sort((a, b) => b.path.length - a.path.length)
    .find((s) =>
      s.path === "/" ? pathname === "/" : pathname === s.path || pathname.startsWith(`${s.path}/`),
    );
}
