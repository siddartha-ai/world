import { Link, useLocation } from "react-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/states";
import type { Section } from "./section";
import { globalSearchString } from "./global-filters";
import { PageContainer, PageHeader } from "./page";

/**
 * The honest placeholder for a section that is not built yet: what it will
 * hold and where it sits on the roadmap. No sample data, no fake controls.
 */
export function ComingSoonPage({ section }: { section: Section }) {
  const location = useLocation();
  const Icon = section.icon;
  return (
    <PageContainer>
      <PageHeader
        title={section.label}
        icon={<Icon aria-hidden="true" />}
        description={section.summary}
        actions={<Badge tone="outline">Not built yet</Badge>}
      />
      <div className="rounded-md border border-dashed border-border bg-surface-1">
        <EmptyState
          kind="unavailable"
          title={`${section.label} is not available yet`}
          description={
            <>
              <p>
                This section has no data source or features yet, so it shows nothing rather than
                sample data.
              </p>
              <p className="mt-1">
                {section.roadmap
                  ? `Planned in the roadmap under ${section.roadmap}.`
                  : "It is not scheduled on the roadmap yet."}
              </p>
            </>
          }
          action={
            <Button asChild variant="outline" size="sm">
              <Link to={`/${globalSearchString(new URLSearchParams(location.search))}`}>
                Go to Global Overview
              </Link>
            </Button>
          }
        />
      </div>
    </PageContainer>
  );
}
