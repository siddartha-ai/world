import { NavLink, useLocation, useMatch } from "react-router";
import { Tooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { globalSearchString } from "./global-filters";
import { SECTION_GROUP_LABELS, type Section, type SectionGroup } from "./section";

interface SectionNavProps {
  sections: readonly Section[];
  /** Icons only, with the label in a tooltip (the collapsed sidebar). */
  collapsed?: boolean;
  /** Called after a link is followed (closes the mobile drawer). */
  onNavigate?: () => void;
  className?: string;
}

const GROUP_ORDER: SectionGroup[] = ["monitor", "domains", "analysis", "platform"];

/** The section links, grouped. Links carry the global filters along. */
export function SectionNav({
  sections,
  collapsed = false,
  onNavigate,
  className,
}: SectionNavProps) {
  const location = useLocation();
  const search = globalSearchString(new URLSearchParams(location.search));

  return (
    <div className={cn("flex flex-col gap-3", className)}>
      {GROUP_ORDER.map((group) => {
        const items = sections.filter((s) => s.group === group);
        if (items.length === 0) return null;
        const headingId = `nav-group-${group}`;
        return (
          <div key={group} className="flex flex-col gap-0.5">
            <h2
              id={headingId}
              className={cn("px-2 pb-1 type-label text-foreground-subtle", collapsed && "sr-only")}
            >
              {SECTION_GROUP_LABELS[group]}
            </h2>
            <ul aria-labelledby={headingId} className="flex flex-col gap-0.5">
              {items.map((section) => (
                <li key={section.id}>
                  <SectionLink
                    section={section}
                    search={search}
                    collapsed={collapsed}
                    onNavigate={onNavigate}
                  />
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}

function SectionLink({
  section,
  search,
  collapsed,
  onNavigate,
}: {
  section: Section;
  search: string;
  collapsed: boolean;
  onNavigate: (() => void) | undefined;
}) {
  const Icon = section.icon;
  const soon = section.status === "coming-soon";
  // Not NavLink's own function className: the tooltip merges class names as text.
  const isActive = useMatch({ path: section.path, end: section.path === "/" }) !== null;
  const link = (
    <NavLink
      to={{ pathname: section.path, search }}
      end={section.path === "/"}
      onClick={onNavigate}
      aria-label={collapsed ? `${section.label}${soon ? " (not built yet)" : ""}` : undefined}
      className={cn(
        "group relative flex h-8 items-center gap-2.5 rounded-md px-2 text-sm transition-colors duration-100",
        "focus-visible:focus-ring",
        isActive
          ? "bg-accent-subtle text-accent-subtle-foreground"
          : "text-foreground-muted hover:bg-surface-3 hover:text-foreground",
        collapsed && "justify-center px-0",
      )}
    >
      {isActive ? (
        <span
          aria-hidden="true"
          className="absolute inset-y-1.5 left-0 w-0.5 rounded-xs bg-accent"
        />
      ) : null}
      <Icon aria-hidden="true" className="size-4 shrink-0" strokeWidth={1.75} />
      {collapsed ? null : (
        <>
          <span className="min-w-0 flex-1 truncate">{section.label}</span>
          {soon ? (
            <span className="text-2xs text-foreground-subtle">
              <span aria-hidden="true">Soon</span>
              <span className="sr-only">(not built yet)</span>
            </span>
          ) : null}
        </>
      )}
    </NavLink>
  );
  return collapsed ? (
    <Tooltip content={section.label} side="right">
      {link}
    </Tooltip>
  ) : (
    link
  );
}
